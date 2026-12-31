#!/usr/bin/env python3
"""工位门自动审计 v4（2026-12-31三道封堵：哈希锚比对，锚路径写死
~/changpian/锚_勿改/哈希锚_20261231.txt，对应Zhang D盘
D:\\长篇小说\\00_工作流流程\\锚_勿改_一票否决\\哈希锚.txt；授权卡出现锚路径或
station_gate.py/gate_audit.py/工位门总账.md，Zhang一票否决。脚本哈希与锚不符=被改，报警；
总账每跑门追加故不比整文件哈希，靠哈希链验删改。）
原说明：工位门自动审计（2026-12-30 Zhang令：不许把查账转交Zhang）。
由hook定时轮询，只在发现新异常时唤醒agent报Zhang；无异常静默。
查：未解决FAIL、站序跳站、pass绑定的交付物被换稿、manifest建了没跑门、
新篇目文件夹有稿件活动却无任何门记录。输出JSON，异常非空退出码2。
"""
import hashlib, json, os, re, sys, datetime, glob

HOME = os.path.expanduser("~")
LEDGER = os.environ.get("GATE_AUDIT_LEDGER") or os.path.join(HOME, "changpian/工位门总账.md")  # 环境变量仅供对抗测试
V3_EPOCH = datetime.datetime(2026, 12, 31, 4, 30)  # v3上线时刻（VM时钟，=CST 12:30）；此后pass须在总账有PASS行
BASELINE = datetime.datetime(2026, 12, 30, 14, 20)   # 此前为评审测试入账，不审计
ORPHAN_BASELINE = datetime.datetime(2026, 12, 31, 0, 0)  # 分田为v2前在飞已知件
CHAINS = {
    "short": ["选题", "大纲", "初稿", "Claude融合", "soiyu改写", "双检定稿", "朱雀", "封面", "投稿包", "复盘"],
    "long": ["L0选题", "L1定盘", "L2设定", "L3卷纲", "L4细纲", "L5批次", "L6复盘", "L8投稿"],
}

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()

def main():
    now = datetime.datetime.now()
    anomalies = []
    entries = []
    if os.path.isfile(LEDGER):
        for line in open(LEDGER, encoding="utf-8", errors="ignore"):
            m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (PASS|FAIL) track=(\S+) station=(\S+) piece=(.+?) manifest=(\S+)", line)
            if not m:
                continue
            ts = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
            if ts < BASELINE:
                continue
            entries.append({"ts": ts, "verdict": m.group(2), "track": m.group(3),
                            "station": m.group(4), "piece": m.group(5), "manifest": m.group(6)})
    # 0) 明账豁免登记（waivers）：Zhang拍板豁免不等于PASS。审计只认登记文件，
    # 交付物现行哈希与登记current_sha256一致才不报换稿，再改动仍报警；
    # 登记的manifest哈希对应的未解决FAIL/manifest未跑门不再报。
    waived_artifacts = {}   # path -> current_sha256
    waived_manifests = set()  # sha256前16位
    _roots0 = [os.path.join(HOME, "qimao/篇目"), os.path.join(HOME, "changpian/无名尸"), os.path.join(HOME, "changpian/分红了"),
               os.path.join(HOME, "changpian/番茄半连载")]
    for root in _roots0:
        for p in glob.glob(root + "/**/*waivers*.json", recursive=True):
            try:
                rec = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(rec, dict) or rec.get("type") != "waivers" or not rec.get("approved_by") or not rec.get("date"):
                continue
            for a in rec.get("artifacts") or []:
                if isinstance(a, dict) and a.get("path") and a.get("current_sha256"):
                    waived_artifacts[a["path"]] = a["current_sha256"]
            for mf in rec.get("manifests") or []:
                if isinstance(mf, dict) and mf.get("sha256"):
                    waived_manifests.add(str(mf["sha256"])[:16])
            for x in rec.get("unresolved_fail_manifest_sha256_prefix") or []:
                waived_manifests.add(str(x)[:16])
    # 1) 未解决FAIL：同篇同站之后无PASS，且已超3小时或已有更后站PASS
    for i, e in enumerate(entries):
        if e["verdict"] != "FAIL":
            continue
        if e["manifest"] in waived_manifests:
            continue
        later = entries[i + 1:]
        if any(x["piece"] == e["piece"] and x["station"] == e["station"] and x["verdict"] == "PASS" for x in later):
            continue
        chain = CHAINS.get(e["track"], [])
        skipped = any(x["piece"] == e["piece"] and x["verdict"] == "PASS" and e["station"] in chain
                      and x["station"] in chain and chain.index(x["station"]) > chain.index(e["station"]) for x in later)
        if skipped:
            anomalies.append(f"FAIL未修复就推进后站: {e['piece']} {e['station']} {e['ts']}")
        elif now - e["ts"] > datetime.timedelta(hours=24):
            anomalies.append(f"FAIL超24小时未解决: {e['piece']} {e['station']} {e['ts']}")
    # 2) PASS站序跳站
    last_pass = {}
    for e in entries:
        if e["verdict"] != "PASS" or e["track"] not in CHAINS:
            continue
        chain = CHAINS[e["track"]]
        if e["station"] not in chain:
            continue
        key = (e["track"], e["piece"])
        prev = last_pass.get(key)
        if prev is not None and chain.index(e["station"]) > chain.index(prev) + 1 and not (e["track"] == "long" and e["station"] == "L8投稿"):
            anomalies.append(f"站序跳站: {e['piece']} {prev} -> {e['station']}")
        if prev is None or chain.index(e["station"]) >= chain.index(prev):
            last_pass[key] = e["station"]
    # 3) pass文件绑定的交付物换稿 + 4) manifest建了没跑门
    ledger_manifests = {e["manifest"] for e in entries}
    roots = os.environ["GATE_AUDIT_ROOTS"].split(":") if os.environ.get("GATE_AUDIT_ROOTS") else \
        [os.path.join(HOME, "qimao/篇目"), os.path.join(HOME, "changpian/无名尸"), os.path.join(HOME, "changpian/分红了"),
         os.path.join(HOME, "changpian/番茄半连载")]
    # 同站重跑旧pass保留（_v2后缀）：同一交付物只要有任一份PASS绑定当前哈希，
    # 旧pass的哈希不符属已被新版取代，不再报；无任何现行PASS覆盖才报换稿。
    bindings = []  # (piece, station, artifact_path, matches_current)
    for root in roots:
        for p in glob.glob(root + "/**/*pass*.json", recursive=True):
            try:
                rec = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(rec, dict) or rec.get("verdict") != "PASS":
                continue
            for a in rec.get("artifacts") or []:
                ap = a.get("path", "")
                if os.path.isfile(ap):
                    bindings.append((rec.get("piece"), rec.get("station"), ap, sha(ap) == a.get("sha256")))
    covered = {ap for _, _, ap, ok in bindings if ok}
    reported = set()
    for piece, station, ap, ok in bindings:
        if not ok and waived_artifacts.get(ap) == sha(ap):
            continue  # 明账豁免且现行哈希与登记一致；再改动哈希不符仍报
        if not ok and ap not in covered and ap not in reported:
            reported.add(ap)
            anomalies.append(f"PASS后交付物被改（换稿）: {piece} {station} {ap}")
    for root in roots:
        for p in glob.glob(root + "/**/*manifest*.json", recursive=True):
            if datetime.datetime.fromtimestamp(os.path.getmtime(p)) < BASELINE:
                continue
            if sha(p)[:16] not in ledger_manifests and sha(p)[:16] not in waived_manifests and now - datetime.datetime.fromtimestamp(os.path.getmtime(p)) > datetime.timedelta(hours=24):
                anomalies.append(f"manifest建了超24小时没跑门: {p}")
    # 5) 新篇目有活动无门记录（2026-12-31起）
    if now >= ORPHAN_BASELINE:
        pieces_in_ledger = {e["piece"] for e in entries}
        for folder in glob.glob(os.path.join(HOME, "qimao/篇目/*")):
            name = os.path.basename(folder)
            if any(k in name for k in ["待选", "待定", "_模板"]):
                continue
            recent = [f for f in glob.glob(folder + "/**/*.txt", recursive=True)
                      if datetime.datetime.fromtimestamp(os.path.getmtime(f)) >= ORPHAN_BASELINE
                      and now - datetime.datetime.fromtimestamp(os.path.getmtime(f)) < datetime.timedelta(hours=24)]
            if not recent:
                continue
            has_gate = glob.glob(folder + "/**/*manifest*.json", recursive=True) or glob.glob(folder + "/**/*pass*.json", recursive=True)
            if not has_gate and not any(name.split("_")[-1] in p or p in name for p in pieces_in_ledger):
                anomalies.append(f"篇目有稿件活动但无工位门记录: {name}")
    # 6) 章名重复（2026-12-31豆包发布时发现47/63同名后补）
    import glob as _g, collections as _c
    for root in [os.path.join(HOME, "changpian/番茄半连载/书/正文")]:
        titles = _c.Counter()
        for f in _g.glob(root + "/第*.txt"):
            t = os.path.basename(f).split("_", 1)[-1][:-4]
            titles[t] += 1
        for t, n in titles.items():
            if n > 1:
                anomalies.append(f"章名重复{n}次: {t}")
    # 7) 总账哈希链验真（v3起带chain=的行，删改任一行断链）+ 8) 孤儿pass（v3后pass不在总账=伪造/假账本）
    if os.path.isfile(LEDGER):
        _lines = [l.rstrip("\n") for l in open(LEDGER, encoding="utf-8", errors="ignore") if l.strip()]
        for i, line in enumerate(_lines):
            if " chain=" not in line:
                continue
            entry, chain = line.rsplit(" chain=", 1)
            prev_line = _lines[i - 1] if i else ""
            expect = hashlib.sha256((prev_line + "|" + entry).encode()).hexdigest()[:16]
            if chain.strip() != expect:
                anomalies.append(f"总账哈希链断裂（删改账本）: 第{i+1}行 {line[:60]}")
    ledger_pass_manifests = {e["manifest"] for e in entries if e["verdict"] == "PASS"}
    for root in roots:
        for p in glob.glob(root + "/**/*pass*.json", recursive=True):
            try:
                rec = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(rec, dict) or rec.get("verdict") != "PASS":
                continue
            try:
                ts = datetime.datetime.fromisoformat(str(rec.get("ts", "")))
            except Exception:
                ts = datetime.datetime.fromtimestamp(os.path.getmtime(p))
            if ts >= V3_EPOCH and str(rec.get("manifest_sha256", ""))[:16] not in ledger_pass_manifests:
                anomalies.append(f"孤儿pass不在总账（伪造pass或假账本跑门）: {p}")
    # 9) 哈希锚比对（v4封堵一）：锚文件路径写死，脚本被改/锚缺失即报警
    anchor_path = os.environ.get("GATE_ANCHOR_PATH") or os.path.join(HOME, "changpian/锚_勿改/哈希锚_20261231.txt")
    if not os.path.isfile(anchor_path):
        anomalies.append(f"哈希锚文件缺失（锚_勿改_一票否决）: {anchor_path}")
    else:
        anchored = 0
        for line in open(anchor_path, encoding="utf-8", errors="ignore"):
            mm = re.match(r"([0-9a-f]{64})\s+\*?(.+)$", line.strip())
            if not mm:
                continue
            want, target = mm.group(1), mm.group(2).strip()
            if os.path.basename(target) == "工位门总账.md":
                continue  # 总账追加式增长，整哈希必变，靠第7项哈希链验删改
            anchored += 1
            if not os.path.isfile(target):
                anomalies.append(f"哈希锚目标文件缺失: {target}")
            elif sha(target) != want:
                anomalies.append(f"哈希锚不符（底层文件被改，Zhang一票否决核对）: {target}")
        if anchored == 0:
            anomalies.append("哈希锚文件无有效条目（锚被清空）")
    print(json.dumps({"checked_at": now.isoformat(timespec="seconds"), "ledger_entries": len(entries),
                      "anomalies": anomalies}, ensure_ascii=False))
    return 2 if anomalies else 0

if __name__ == "__main__":
    sys.exit(main())
