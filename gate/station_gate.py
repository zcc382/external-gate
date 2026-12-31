#!/usr/bin/env python3
"""工位门 v4（2026-12-31 Zhang令落地三道封堵，v3基础上加固）。
v4新增：选题站扫榜清单抽查（scan_list书名清单+评审scan_spotcheck子集核对，防没扫榜写40本）；
双检站最小改动量（double_check改前文件哈希+逻辑/清晰修复计数+脚本算汉字diff，防每章改1字敷衍）；
必读内容探针（readlist每件probe_quote+probe_line+key_point，防列了没读）。
哈希锚比对在gate_audit.py（锚路径写死，脚本被改审计报警，Zhang一票否决）。
v3新增：生成/评审id须含运行时agent UUID（父agent可查subagent记录核对）；
必读条目须带文件sha256脚本重算；执行项证据须带evidence_quote且在证据文件原文中；
评审JSON须带artifact_counts汉字复算+review_record_sha256；评审记录须提篇名/站名/每必填项/交付物哈希前缀；
上一站pass须在总账有对应PASS行（整套伪造prev拦截）；总账哈希链防删改；豁免须approved_by=Zhang；
朱雀须附证据文件；短篇正文站汉字量与重复句硬查。堵不住的明账见唯一权威流程v3节。

基线全部写死在本脚本，不认manifest自报：必读文件集合、每站必填执行项、
站序、阈值。manifest只提供证据。缺证据/证据无效默认FAIL。
用法: station_gate.py manifest.json --write-pass pass.json
每次运行追加总账 ~/changpian/工位门总账.md（PASS/FAIL都入账）。
评审结论须为结构化JSON文件: {piece,station,reviewer_id,verdict,
artifact_sha256:[...],items:{必填项id:"pass"}}，与manifest逐项互核。
"""
import difflib, hashlib, json, os, re, sys, datetime

HOME = os.path.expanduser("~")
LEDGER = os.environ.get("STATION_GATE_LEDGER") or os.path.join(HOME, "changpian/工位门总账.md")  # 环境变量仅供对抗测试隔离账本；真跑用默认账，假账pass会被审计孤儿pass+下一站prev查账拦截
UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

REQUIRED_READS_COMMON = [
    "changpian/核心记忆_每日强制读取.md",
    "changpian/强制读取清单.md",
    "changpian/01_总控手册.md",
    "changpian/唯一权威流程_20261230.md",
    "changpian/编辑审核固定标准_定版.md",
    "changpian/长篇写作学习手册v2_证据核实版_20261229.md",
    "qimao/03_写作教训库.md",
]
REQUIRED_READS = {
    "short": REQUIRED_READS_COMMON + ["qimao/短篇故事工作流_定版.md", "qimao/短篇故事写作手册_定版.md", "qimao/02_风格卡.md", "qimao/soiyu改写标准_定版.md"],
    "long": REQUIRED_READS_COMMON,
}

CATALOG = {
    "short": {
        "选题": {"缺口三查": "field", "骨架查重": "review", "标题字数": "script", "一句话引擎": "field"},
        "大纲": {"证据链地基": "review", "节界表编码": "field", "真输动机": "review", "清算执行主体": "field", "首兑现位置": "script", "相邻节型查重": "review"},
        "初稿": {"计数": "script", "对白分档": "script", "视角集中": "review", "单模式滑行": "review", "格式残留": "script"},
        "Claude融合": {"粘贴包符号": "script", "采纳拒绝计数": "field", "锁定句未动": "script"},
        "soiyu改写": {"档位参数": "field", "原始输出哈希": "script", "保留率相似度": "script"},
        "双检定稿": {"逻辑检": "review", "清晰检": "review", "修复处数": "field", "金额链": "script", "格式残留": "script", "质检十一项": "script", "冷读": "review", "视角集中": "review"},
        "朱雀": {"分数登记": "field", "测稿哈希": "script"},
        "封面": {"尺寸规格": "script", "笔名": "field", "贴情节": "review"},
        "投稿包": {"六件加核销表": "field", "人物标签类型": "field", "门面核销": "field", "正文哈希": "script"},
        "复盘": {"结果登记": "field", "病根定位": "field", "前置防线": "field", "教训回写": "field"},
    },
    "long": {
        "L0选题": {"扫榜计数": "field", "缺口三查": "field", "骨架查重": "review"},
        "L1定盘": {"引擎": "field", "Zhang签核": "field", "门面预检": "review", "风格卡": "field"},
        "L2设定": {"人物卡": "field", "账本初始化": "field", "Zhang签核": "field", "人物关系表": "field", "世界观": "field"},
        "L3卷纲": {"兑现三栏": "field", "伏笔登记": "field", "Zhang签核": "field"},
        "L4细纲": {"变奏编码": "field", "证据链地基": "review", "首兑现落袋": "review", "无待锁": "script"},
        "L5批次": {"计数": "script", "对白分档": "script", "Claude融合记录": "field", "soiyu档位": "field", "双检": "review", "账本回写": "field", "格式残留": "script", "风格卡入包": "field", "在场人物卡关系行入包": "field"},
        "L6复盘": {"结果登记": "field", "教训回写": "field", "中期体检": "field"},
        "L8投稿": {"门面门8项": "field", "材料齐全": "field", "正文哈希": "script"},
    },
}
CHAINS = {t: list(s.keys()) for t, s in CATALOG.items()}
# 允许的上一站（默认紧邻上一站；长篇批次循环、存稿投稿、打回重跑同站走明边）
ALLOWED_PREV = {
    ("long", "L4细纲"): {"L3卷纲", "L5批次", "L6复盘"},
    ("long", "L5批次"): {"L4细纲", "L5批次", "L6复盘"},
    ("long", "L6复盘"): {"L5批次"},
    ("long", "L8投稿"): {"L5批次", "L6复盘"},
}
# 2026-12-31 Zhang定版：番茄半连载工作流废弃，只留长篇工作流一套；半连载必读集已删，mode填番茄半连载直接FAIL
DEPRECATED_MODE = "番茄半连载"
MODES = {"七猫长篇": "long", "书旗长篇": "long", "短篇": "short"}
NEVER_WAIVE = {"Zhang签核"}
TEXT_EXTS = {".txt", ".md", ".text", ""}
RESIDUE_SYMS = ["「", "」", "『", "』", "【", "】", "**", "`", '"']
BAD_EVIDENCE = ["[待锁]", "待锁", "TBD", "待定", "待填"]

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def count_lines(p):
    n, last = 0, b""
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            n += chunk.count(b"\n"); last = chunk[-1:]
    size = os.path.getsize(p)
    return size, n + (0 if size == 0 or last == b"\n" else 1)

def rp(p):
    return os.path.realpath(os.path.expanduser(str(p)))

def main():
    fails, counts = [], {}
    manifest_path = sys.argv[1] if len(sys.argv) > 1 else ""
    write_pass = None
    if "--write-pass" in sys.argv:
        i = sys.argv.index("--write-pass")
        write_pass = sys.argv[i + 1] if i + 1 < len(sys.argv) else None
    m = {}
    try:
        m = json.load(open(manifest_path, encoding="utf-8"))
        if not isinstance(m, dict):
            raise ValueError("manifest顶层须为对象")
    except Exception as e:
        fails.append(f"manifest读不了: {e}")
        return finish(m, manifest_path, fails, counts, write_pass)

    track, station, piece = m.get("track"), m.get("station"), m.get("piece")
    gen, rev = m.get("generator_id"), m.get("reviewer_id")
    counts.update(track=track, station=station, piece=piece)
    if track not in CATALOG:
        fails.append(f"track无效（须short/long）: {track}")
        return finish(m, manifest_path, fails, counts, write_pass)
    chain = CHAINS[track]
    if station not in chain:
        fails.append(f"station不在{track}站序内: {station}（站序{chain}）")
        return finish(m, manifest_path, fails, counts, write_pass)
    if not isinstance(piece, str) or not piece.strip():
        fails.append("piece必填非空")
    for name, val in [("generator_id", gen), ("reviewer_id", rev)]:
        if not isinstance(val, str) or not val.strip():
            fails.append(f"{name}必填非空")
    if isinstance(gen, str) and isinstance(rev, str) and gen.strip().casefold() == rev.strip().casefold():
        fails.append("评审者与生成者相同（自查不算评审）")
    gen_uuid = UUID_RE.search(gen).group(0).lower() if isinstance(gen, str) and UUID_RE.search(gen) else None
    rev_uuid = UUID_RE.search(rev).group(0).lower() if isinstance(rev, str) and UUID_RE.search(rev) else None
    if not gen_uuid:
        fails.append("generator_id须含运行时agent UUID（任意字符串身份不认，父agent须能查subagent记录）")
    if not rev_uuid:
        fails.append("reviewer_id须含独立评审子agent的运行时UUID（任意字符串身份不认）")
    if gen_uuid and rev_uuid and gen_uuid == rev_uuid:
        fails.append("生成者与评审者UUID相同（换马甲自查）")
    counts["generator_uuid"], counts["reviewer_uuid"] = gen_uuid, rev_uuid

    # mode校验：mode一旦填写必须合法且与track/声明文件对账；半连载模式已废弃
    mode = m.get("mode")
    counts["mode"] = mode
    if mode == DEPRECATED_MODE:
        fails.append("番茄半连载工作流2026-12-31已废弃，只走长篇工作流（七猫长篇/书旗长篇）")
    if mode is not None:
        if mode not in MODES:
            fails.append(f"mode无效: {mode}（须{sorted(MODES)}）")
        elif MODES[mode] != track:
            fails.append(f"mode={mode}与track={track}不符")
        decl_path = m.get("mode_declaration_path")
        decl_sha = str(m.get("mode_declaration_sha256", "")).lower()
        if not isinstance(decl_path, str) or not decl_path.strip():
            fails.append("mode已填但缺mode_declaration_path")
        elif not os.path.isfile(rp(decl_path)):
            fails.append(f"模式声明文件不存在: {decl_path}")
        else:
            if sha256_file(rp(decl_path)) != decl_sha:
                fails.append("模式声明sha256与文件实测不符")
            try:
                decl_text = open(rp(decl_path), encoding="utf-8").read()
            except Exception:
                decl_text = ""
                fails.append("模式声明非UTF-8文本")
            if not re.search(rf"^模式={re.escape(str(mode))}\s*$", decl_text, re.M):
                fails.append(f"模式声明文件内无「模式={mode}」行（声明与manifest不符）")

    readlist = m.get("readlist")
    if not isinstance(readlist, list):
        fails.append("readlist须为数组"); readlist = []
    seen, read_paths, read_shas, read_entries = set(), set(), {}, {}
    for r in readlist:
        if not isinstance(r, dict) or not isinstance(r.get("path"), str):
            fails.append("readlist条目格式不对（须{path,bytes,lines}）"); continue
        p = rp(r["path"])
        if p in seen:
            fails.append(f"readlist重复计数: {p}"); continue
        seen.add(p)
        if not os.path.isfile(p):
            fails.append(f"读取清单文件不存在: {p}"); continue
        size, lines = count_lines(p)
        if size == 0:
            fails.append(f"读取清单空文件不计数: {p}"); continue
        if type(r.get("bytes")) is not int or type(r.get("lines")) is not int:
            fails.append(f"读取清单bytes/lines须为整数: {p}"); continue
        if r["bytes"] != size:
            fails.append(f"字节不符 {p}: 清单{r['bytes']} 实测{size}")
        if r["lines"] != lines:
            fails.append(f"行数不符 {p}: 清单{r['lines']} 实测{lines}")
        read_paths.add(p); read_shas[p] = str(r.get("sha256", "")).lower(); read_entries[p] = r
    required = {rp(os.path.join(HOME, x)) for x in REQUIRED_READS[track]}
    missing = required - read_paths
    counts["readlist"] = len(read_paths); counts["required_reads"] = len(required)
    if missing:
        fails.append("必读文件缺件: " + ", ".join(sorted(os.path.basename(x) for x in missing)))
    for p in sorted(required & read_paths):
        if read_shas.get(p) != sha256_file(p):
            fails.append(f"必读文件sha256缺失或与实测不符（只报字节行数不算读过）: {os.path.basename(p)}")
    # v4必读内容探针：每件必读须引原文一行+写要点，防readlist列了没真读
    _probes, _keys = set(), set()
    for p in sorted(required & read_paths):
        r = read_entries.get(p, {})
        quote, pline, key = r.get("probe_quote"), r.get("probe_line"), r.get("key_point")
        try:
            _flines = open(p, encoding="utf-8", errors="ignore").read().splitlines()
        except Exception:
            _flines = []
        if not isinstance(quote, str) or len(quote.strip()) < 8:
            fails.append(f"必读内容探针缺失（probe_quote须引原文≥8字）: {os.path.basename(p)}")
        elif not isinstance(pline, int) or isinstance(pline, bool) or not (1 <= pline <= len(_flines)):
            fails.append(f"必读内容探针行号无效（probe_line）: {os.path.basename(p)}")
        elif quote.strip() not in _flines[pline - 1]:
            fails.append(f"必读内容探针引文不在所报行（没真读/伪造探针）: {os.path.basename(p)}:{pline}")
        elif quote.strip() in _probes:
            fails.append(f"必读内容探针引文重复（复制探针）: {os.path.basename(p)}")
        else:
            _probes.add(quote.strip())
        if not isinstance(key, str) or len(re.findall(r"[\u4e00-\u9fff]", key)) < 8:
            fails.append(f"必读要点缺失（key_point须≥8汉字）: {os.path.basename(p)}")
        elif key.strip() in _keys:
            fails.append(f"必读要点重复（复制要点）: {os.path.basename(p)}")
        else:
            _keys.add(key.strip())
    counts["read_probes"] = len(_probes)

    arts = m.get("artifacts")
    if not isinstance(arts, list) or not arts:
        fails.append("artifacts须为非空数组"); arts = []
    art_paths, art_hashes, residue = [], [], 0
    art_texts = {}
    for a in arts:
        if not isinstance(a, dict) or not isinstance(a.get("path"), str):
            fails.append("artifacts条目格式不对（须{path,sha256}）"); continue
        p = rp(a["path"])
        if p in art_paths:
            fails.append(f"交付物重复: {p}"); continue
        art_paths.append(p)
        if not os.path.isfile(p):
            fails.append(f"交付物不存在: {p}"); continue
        if os.path.getsize(p) == 0:
            fails.append(f"交付物空文件: {p}"); continue
        h = sha256_file(p); art_hashes.append(h)
        if str(a.get("sha256", "")).lower() != h:
            fails.append(f"交付物哈希不符: {p}")
        if os.path.splitext(p)[1].lower() in TEXT_EXTS:
            try:
                text = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                fails.append(f"交付物非UTF-8文本: {p}"); continue
            art_texts[p] = text
            if os.path.splitext(p)[1].lower() == ".md":
                for sym in ["「", "」", "『", "』"]:
                    residue += text.count(sym)
            else:
                for sym in RESIDUE_SYMS:
                    residue += text.count(sym)
                for line in text.splitlines():
                    s = line.strip()
                    if s.startswith("#") or s.startswith("- ") or re.fullmatch(r"={3,}|-{3,}", s):
                        residue += 1
    counts["artifacts"] = len(art_paths); counts["residue"] = residue
    if residue:
        fails.append(f"格式残留{residue}处")
    # 内容最低校验：正文站交付物须是够字数的真文本且非模板复读
    CONTENT_STATIONS = {"L5批次", "初稿", "双检定稿"}
    if station in CONTENT_STATIONS:
        hanzi = {p: len(re.findall(r"[\u4e00-\u9fff]", t)) for p, t in art_texts.items()}
        counts["artifact_hanzi"] = hanzi and max(hanzi.values()) or 0
        if not art_texts:
            fails.append("正文站交付物无UTF-8文本（二进制/垃圾充交付）")
        for p in art_paths:
            if p not in art_texts:
                fails.append(f"正文站交付物非文本: {p}")
            elif hanzi.get(p, 0) < 300:
                fails.append(f"正文站交付物汉字过少（{hanzi.get(p,0)}<300）: {p}")
        min_hanzi = 8000 if station == "L5批次" else 3000
        if hanzi and max(hanzi.values()) < min_hanzi:
            fails.append(f"正文站最大交付物汉字{max(hanzi.values())}<{min_hanzi}（量级不足）")
        dup_limit = 3  # 正常批≤2，≥3 FAIL
        for p, t in art_texts.items():
            sents = [re.sub(r"[^\u4e00-\u9fff]", "", s) for s in re.split(r"[。！？\n]", t)]
            sents = [s for s in sents if len(s) >= 10]
            seen_s, dup = set(), 0
            for s in sents:
                if s in seen_s:
                    dup += 1
                seen_s.add(s)
            counts["dup_sentences"] = max(counts.get("dup_sentences", 0), dup)
            if dup >= dup_limit:
                fails.append(f"交付物模板重复句{dup}处（≥10汉字整句复现，上限{dup_limit-1}）: {p}")
    for p in art_paths:
        if p in read_paths:
            fails.append(f"交付物与必读文件同路径（拿规则充交付）: {p}")
        if p == rp(manifest_path):
            fails.append("交付物与manifest同路径")

    catalog = CATALOG[track][station]
    waivers = m.get("waivers") or []
    waived = {}
    if not isinstance(waivers, list):
        fails.append("waivers须为数组"); waivers = []
    for w in waivers:
        if isinstance(w, dict) and w.get("item") in catalog and str(w.get("reason", "")).strip() and str(w.get("date", "")).strip() and w.get("approved_by") == "Zhang":
            waived[w["item"]] = w
        else:
            fails.append(f"豁免登记无效（须item在目录内+date+reason+approved_by=Zhang）: {w}")
    counts["waivers"] = sorted(waived)
    # waivers：全局至多一项、签核永不豁免（半连载白名单2026-12-31随模式废弃删除）
    if len(waived) > 1:
        fails.append(f"waivers至多一项，实豁免{len(waived)}项: {sorted(waived)}")
    if NEVER_WAIVE & set(waived):
        fails.append(f"不可豁免项被豁免: {sorted(NEVER_WAIVE & set(waived))}")
    items = m.get("execution_items")
    if not isinstance(items, list):
        fails.append("execution_items须为数组"); items = []
    by_id = {}
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("id"), str):
            fails.append("执行项格式不对（须含id）"); continue
        if it["id"] in by_id:
            fails.append(f"执行项id重复: {it['id']}")
        by_id[it["id"]] = it
    counts["execution_items"] = len(by_id); counts["required_items"] = len(catalog)
    for iid, check in catalog.items():
        if iid in waived:
            continue
        it = by_id.get(iid)
        if it is None:
            fails.append(f"必填执行项缺失: {iid}"); continue
        if it.get("check") != check:
            fails.append(f"执行项{iid}检查方式须为{check}，实填{it.get('check')}")
        if not str(it.get("rule", "")).strip():
            fails.append(f"执行项{iid} rule为空")
        ev = it.get("evidence")
        if not isinstance(ev, str) or len(ev.strip()) < 8:
            fails.append(f"执行项{iid}证据过短或非字符串"); continue
        if any(b in ev for b in BAD_EVIDENCE):
            fails.append(f"执行项{iid}证据含待锁/待定"); continue
        mm = re.search(r"(~?/[\w\u4e00-\u9fff.\-/]+?)(?::(\d+))?(?:\s|$|，|。|；)", ev + " ")
        if not mm or not os.path.isfile(rp(mm.group(1))):
            fails.append(f"执行项{iid}证据未引用真实文件: {ev[:60]}")
        else:
            evp = rp(mm.group(1))
            if evp == rp(manifest_path):
                fails.append(f"执行项{iid}证据引用manifest自身（自证）")
            if mm.group(2):
                _, total = count_lines(evp)
                if int(mm.group(2)) > total:
                    fails.append(f"执行项{iid}证据行号{mm.group(2)}超过文件总行数{total}")
            quote = it.get("evidence_quote")
            if not isinstance(quote, str) or len(quote.strip()) < 6:
                fails.append(f"执行项{iid}缺evidence_quote（须引证据文件原文≥6字）")
            else:
                try:
                    ev_text = open(evp, encoding="utf-8").read()
                except Exception:
                    ev_text = ""
                if quote.strip() not in ev_text:
                    fails.append(f"执行项{iid} evidence_quote在证据文件原文中不存在（伪造引用）")
        if it.get("result") != "pass":
            fails.append(f"执行项{iid}结果非pass: {it.get('result')}")

    # v4扫榜清单抽查：选题站须交书名清单，声称扫了多少本清单就得有多少本
    scan_titles = []
    if station in ("选题", "L0选题"):
        scan = m.get("scan_list")
        claimed = m.get("scan_claimed_count")
        if not isinstance(scan, list) or not scan:
            fails.append("选题站缺scan_list扫榜书名清单（没扫榜不许报扫榜计数）")
            scan = []
        for e in scan:
            if not isinstance(e, dict) or len(re.findall(r"[\u4e00-\u9fff]", str(e.get("title", "")))) < 2 or not str(e.get("source", "")).strip():
                fails.append(f"scan_list条目无效（须title+source榜单来源）: {e}")
            else:
                scan_titles.append(str(e["title"]).strip())
        if len(scan_titles) != len(set(scan_titles)):
            fails.append("scan_list书名重复（凑数）")
        if not isinstance(claimed, int) or isinstance(claimed, bool):
            fails.append("选题站须填scan_claimed_count（声称扫榜本数）")
        elif claimed < 20:
            fails.append(f"扫榜声称{claimed}本<20（样本不足不许定题）")
        elif claimed > len(set(scan_titles)):
            fails.append(f"扫榜声称{claimed}本但清单只有{len(set(scan_titles))}本（没扫够虚报）")
        counts["scan_titles"] = len(set(scan_titles))
    # v4双检最小改动量：改前文件+修复计数+脚本算diff，防只改1字敷衍过关
    if station in ("双检定稿", "L5批次") and not ({"修复处数", "双检"} & set(waived)):
        dc = m.get("double_check")
        if not isinstance(dc, dict):
            fails.append("双检站缺double_check（须改前文件+逻辑/清晰修复计数）")
        else:
            bp = rp(dc.get("before_path", "")) if isinstance(dc.get("before_path"), str) else ""
            if not bp or not os.path.isfile(bp):
                fails.append("double_check.before_path改前文件不存在")
            elif str(dc.get("before_sha256", "")).lower() != sha256_file(bp):
                fails.append("double_check改前文件哈希不符")
            elif bp in art_paths:
                fails.append("double_check改前文件与交付物同路径（拿定稿充改前稿）")
            else:
                try:
                    before_hanzi = "".join(re.findall(r"[\u4e00-\u9fff]", open(bp, encoding="utf-8").read()))
                except Exception:
                    before_hanzi = ""
                    fails.append("double_check改前文件非UTF-8文本")
                after_hanzi = ""
                if art_texts:
                    after_hanzi = max(("".join(re.findall(r"[\u4e00-\u9fff]", t)) for t in art_texts.values()), key=len)
                changed = 0
                if before_hanzi and after_hanzi:
                    sm = difflib.SequenceMatcher(None, before_hanzi, after_hanzi, autojunk=False)
                    changed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
                counts["double_check_changed_hanzi"] = changed
                lf, cf, fc = dc.get("logic_fixes"), dc.get("clarity_fixes"), dc.get("fix_count")
                if not all(isinstance(x, int) and not isinstance(x, bool) for x in (lf, cf, fc)):
                    fails.append("double_check修复计数须为整数（logic_fixes/clarity_fixes/fix_count）")
                else:
                    if lf < 1 or cf < 1:
                        fails.append(f"双检逻辑/清晰修复须各≥1处（实填逻辑{lf}清晰{cf}，单检敷衍）")
                    if fc != lf + cf:
                        fails.append(f"double_check fix_count={fc}与逻辑+清晰={lf + cf}对不上")
                    if fc < 5:
                        fails.append(f"双检修复{fc}处<5（最小改动量不足，敷衍过关）")
                if changed < 20:
                    fails.append(f"双检改前改后汉字diff仅{changed}<20（只改几个字敷衍）")
    if station == "朱雀" and "分数登记" not in waived:
        score = m.get("zhuque_human_score")
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            fails.append("朱雀站须填zhuque_human_score（人工特征%）")
        elif score <= 80:
            fails.append(f"朱雀人工特征{score}%未过80线（豁免走waivers登记分数与日期）")
        zev = m.get("zhuque_evidence_path")
        if not isinstance(zev, str) or not os.path.isfile(rp(zev)) or os.path.getsize(rp(zev)) == 0:
            fails.append("朱雀站须附zhuque_evidence_path证据文件（截图/记录，分数自报不算数）")
    rv = m.get("reviewer_verdict") or {}
    rvp = rp(rv.get("path", "")) if isinstance(rv, dict) else ""
    if not rvp or not os.path.isfile(rvp):
        fails.append("评审结论文件缺失")
    else:
        if rvp in art_paths:
            fails.append("评审文件与交付物同路径")
        try:
            verdict = json.load(open(rvp, encoding="utf-8"))
            if not isinstance(verdict, dict):
                raise ValueError("评审结论须为JSON对象")
        except Exception as e:
            fails.append(f"评审结论非结构化JSON: {e}"); verdict = {}
        if verdict:
            if verdict.get("verdict") != "PASS":
                fails.append(f"评审结论非PASS: {verdict.get('verdict')}")
            if verdict.get("piece") != piece or verdict.get("station") != station:
                fails.append("评审结论篇名/站名与manifest不符（旧评审复用）")
            if str(verdict.get("reviewer_id", "")).strip().casefold() != str(rev).strip().casefold():
                fails.append("评审结论reviewer_id与manifest不符")
            vh = {str(x).lower() for x in verdict.get("artifact_sha256") or []}
            if vh != set(art_hashes):
                fails.append("评审结论未绑当前交付物哈希（评审的不是这版稿）")
            vitems = verdict.get("items") or {}
            for iid in catalog:
                if iid in waived:
                    continue
                if vitems.get(iid) != "pass":
                    fails.append(f"评审未逐项判过必填项: {iid}")
            # 评审须自跑复算：artifact_counts汉字数与脚本实测逐件对齐
            vcounts = verdict.get("artifact_counts")
            if not isinstance(vcounts, dict) or not vcounts:
                fails.append("评审结论缺artifact_counts（评审须复算交付物汉字数，不许只判pass）")
            else:
                for p in art_paths:
                    base = os.path.basename(p)
                    real = len(re.findall(r"[\u4e00-\u9fff]", art_texts.get(p, ""))) if p in art_texts else None
                    if real is not None and vcounts.get(base) != real:
                        fails.append(f"评审artifact_counts[{base}]={vcounts.get(base)}与实测汉字{real}不符（评审没真算）")
            if station in ("选题", "L0选题"):
                spot = verdict.get("scan_spotcheck")
                if not isinstance(spot, list) or len({str(x).strip() for x in spot}) < 3:
                    fails.append("评审结论缺scan_spotcheck（评审须抽查≥3本扫榜清单书名）")
                elif not {str(x).strip() for x in spot} <= set(scan_titles):
                    fails.append("评审scan_spotcheck书名不在scan_list清单内（抽查造假）")

    # 评审记录文件必备（填了mode就验）
    rr = m.get("review_record")
    if not rr:
        fails.append("缺review_record评审记录文件（结构化JSON之外须有评审记录）")
    if rr:
        rr_path = rr.get("path") if isinstance(rr, dict) else rr
        rrp = rp(rr_path) if isinstance(rr_path, str) else ""
        if not rrp or not os.path.isfile(rrp):
            fails.append("评审记录文件不存在")
        else:
            if rrp in art_paths or (rvp and rrp == rvp):
                fails.append("评审记录与交付物/评审JSON同路径")
            if isinstance(rr, dict) and rr.get("sha256") and str(rr["sha256"]).lower() != sha256_file(rrp):
                fails.append("评审记录哈希不符")
            try:
                rr_text = open(rrp, encoding="utf-8").read()
            except Exception:
                rr_text = ""
                fails.append("评审记录非UTF-8文本")
            if len(re.findall(r"[\u4e00-\u9fff]", rr_text)) < 100:
                fails.append("评审记录汉字<100（空评审）")
            hanzi_chars = re.findall(r"[\u4e00-\u9fff]", rr_text)
            if hanzi_chars and len(set(hanzi_chars)) < 40:
                fails.append("评审记录汉字种类<40（灌水复读）")
            if isinstance(piece, str) and piece not in rr_text:
                fails.append("评审记录未提篇名（旧记录复用）")
            if station not in rr_text:
                fails.append("评审记录未提站名（旧记录复用）")
            for iid in catalog:
                if iid not in waived and iid not in rr_text:
                    fails.append(f"评审记录未逐项提必填项: {iid}")
            for h in art_hashes:
                if h[:16] not in rr_text:
                    fails.append("评审记录未载交付物哈希前缀（记录与本版稿未绑定）")
            try:
                _v = json.load(open(rvp, encoding="utf-8")) if rvp and os.path.isfile(rvp) else {}
            except Exception:
                _v = {}
            if _v and str(_v.get("review_record_sha256", "")).lower() != sha256_file(rrp):
                fails.append("评审JSON review_record_sha256与评审记录实测不符（记录事后被换）")
            if mode is not None and "模式核对" not in rr_text:
                fails.append("评审记录缺「模式核对」项")

    prev = m.get("prev_station_pass", "__MISSING__")
    idx = chain.index(station)
    ALLOWED_PREV.setdefault((track, station), {chain[idx - 1]} if idx else set()).add(station)
    if idx == 0:
        if prev is not None:
            fails.append("首站prev_station_pass须为null")
    else:
        if prev == "__MISSING__" or prev is None:
            fails.append(f"非首站缺上一站PASS记录（跳站）: 上一站应为{chain[idx-1]}")
        else:
            pp = rp((prev or {}).get("path", "")) if isinstance(prev, dict) else ""
            if not pp or not os.path.isfile(pp):
                fails.append("上一站PASS记录文件缺失")
            else:
                try:
                    prec = json.load(open(pp, encoding="utf-8"))
                except Exception:
                    prec = {}; fails.append("上一站PASS记录非JSON（伪造）")
                if prec:
                    if prec.get("verdict") != "PASS":
                        fails.append("上一站记录结论非PASS")
                    if prec.get("piece") != piece or prec.get("track") != track:
                        fails.append("上一站记录篇名/track不符（跨篇复用）")
                    allowed = ALLOWED_PREV.get((track, station), {chain[idx - 1]})
                    if prec.get("station") not in allowed:
                        fails.append(f"上一站记录站名须为{sorted(allowed)}之一，实为{prec.get('station')}（跳站）")
                    if not re.fullmatch(r"[0-9a-f]{64}", str(prec.get("manifest_sha256", ""))):
                        fails.append("上一站记录manifest哈希无效")
                    else:
                        # 上一站pass须在总账有对应PASS行：整套伪造prev+manifest在此拦截
                        ledger_path = LEDGER
                        found_ledger = False
                        if os.path.isfile(ledger_path):
                            for _line in open(ledger_path, encoding="utf-8", errors="ignore"):
                                if " PASS " in _line and f"manifest={prec['manifest_sha256'][:16]}" in _line \
                                   and f"station={prec.get('station')}" in _line and f"piece={piece}" in _line:
                                    found_ledger = True; break
                        if not found_ledger:
                            fails.append("上一站pass在总账无对应PASS行（整套伪造prev或假账本跑门）")
                    if re.fullmatch(r"[0-9a-f]{64}", str(prec.get("manifest_sha256", ""))):
                        # prev manifest哈希重算：同目录须有文件实测哈希等于记录值
                        prev_dir = os.path.dirname(pp)
                        found_prev_manifest = None
                        try:
                            for fn in os.listdir(prev_dir):
                                fp = os.path.join(prev_dir, fn)
                                if fn.endswith(".json") and os.path.isfile(fp) and fp != pp:
                                    if sha256_file(fp) == prec["manifest_sha256"]:
                                        found_prev_manifest = fp
                                        break
                        except Exception:
                            pass
                        if not found_prev_manifest:
                            fails.append("上一站manifest哈希重算无对应文件（prev伪造或manifest缺失）")
                        else:
                            try:
                                pm = json.load(open(found_prev_manifest, encoding="utf-8"))
                                if pm.get("piece") != piece or pm.get("station") != prec.get("station"):
                                    fails.append("上一站manifest篇名/站名与pass记录不符")
                                if mode is not None and pm.get("mode") != mode:
                                    fails.append("上一站manifest mode与当前mode不符（跨模式串线）")
                            except Exception:
                                fails.append("上一站manifest非JSON")
                    # prev时间戳合理性（伪造旧时间戳拦截）
                    try:
                        pts = datetime.datetime.fromisoformat(str(prec.get("ts", "")))
                        if pts < datetime.datetime(2026, 1, 1) or pts > datetime.datetime.now() + datetime.timedelta(days=1):
                            fails.append(f"上一站记录时间戳异常: {prec.get('ts')}")
                    except Exception:
                        fails.append(f"上一站记录ts无效: {prec.get('ts')}")
                    # 批次单调：L5批次号从文件名解析，prev须为上一批或同批重跑
                    cur_b = re.search(r"批次(\d+)", os.path.basename(manifest_path))
                    prev_b = re.search(r"批次(\d+)", os.path.basename(pp))
                    if station == "L5批次" and cur_b:
                        cur_n = int(cur_b.group(1))
                        if prec.get("station") == "L5批次":
                            if not prev_b or int(prev_b.group(1)) not in (cur_n - 1, cur_n):
                                fails.append(f"批次不单调: 当前批次{cur_n} prev={os.path.basename(pp)}（须上一批或同批重跑）")
                        elif prec.get("station") == "L4细纲" and cur_n != 1:
                            fails.append(f"批次跳批: 当前批次{cur_n} prev为L4细纲（只许批次001接L4）")
                        elif prec.get("station") == "L6复盘" and prev_b and int(prev_b.group(1)) >= cur_n:
                            fails.append(f"批次不单调: L6回边prev批次{prev_b.group(1)}不小于当前{cur_n}")

    if not write_pass:
        fails.append("未指定--write-pass（交付必须生成PASS记录）")
    else:
        wp = rp(write_pass)
        if os.path.exists(wp):
            fails.append(f"--write-pass拒绝覆盖已存在文件: {wp}")
        if wp in art_paths or wp == rp(manifest_path) or (rvp and wp == rvp):
            fails.append("--write-pass与manifest/交付物/评审同路径")
    return finish(m, manifest_path, fails, counts, write_pass, art_paths, art_hashes)

def finish(m, manifest_path, fails, counts, write_pass, art_paths=(), art_hashes=()):
    verdict = "FAIL" if fails else "PASS"
    print(f"工位={m.get('station')} 篇目={m.get('piece')} 计数={counts}")
    for f in fails:
        print("FAIL", f)
    try:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        msha = sha256_file(manifest_path)[:16] if manifest_path and os.path.isfile(manifest_path) else "-"
        entry = f"{ts} {verdict} track={m.get('track')} station={m.get('station')} piece={m.get('piece')} manifest={msha} fails={len(fails)} waivers={counts.get('waivers')} gen={counts.get('generator_uuid')} rev={counts.get('reviewer_uuid')}"
        prev_line = ""
        if os.path.isfile(LEDGER):
            _lines = [l.rstrip("\n") for l in open(LEDGER, encoding="utf-8", errors="ignore") if l.strip()]
            prev_line = _lines[-1] if _lines else ""
        chain = hashlib.sha256((prev_line + "|" + entry).encode()).hexdigest()[:16]
        counts["ledger_chain"] = chain
        with open(LEDGER, "a", encoding="utf-8") as lf:
            lf.write(entry + f" chain={chain}\n")
    except Exception as e:
        print("FAIL 总账写入失败:", e); return 1
    if fails:
        print(f"判定 FAIL（{len(fails)}项）")
        return 1
    rec = {"track": m.get("track"), "station": m.get("station"), "piece": m.get("piece"),
           "verdict": "PASS", "manifest_sha256": sha256_file(manifest_path),
           "artifacts": [{"path": p, "sha256": h} for p, h in zip(art_paths, art_hashes)],
           "reviewer_id": m.get("reviewer_id"), "generator_id": m.get("generator_id"),
           "ledger_chain": counts.get("ledger_chain"),
           "waivers": counts.get("waivers"), "mode": m.get("mode"),
           "ts": datetime.datetime.now().isoformat(timespec="seconds")}
    try:
        json.dump(rec, open(write_pass, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        print("FAIL PASS记录写入失败:", e); return 1
    print(f"判定 PASS（pass记录 {write_pass}，manifest哈希 {rec['manifest_sha256'][:16]}）")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print("FAIL 脚本异常（fail-closed）:", e)
        print("判定 FAIL（异常）")
        sys.exit(1)
