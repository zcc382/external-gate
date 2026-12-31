# External Gate Repo（信任根外部化）

门禁脚本+流程定义放GitHub私有仓，VM内只留执行。改门必须Zhang批。

## 结构
- gate/ station_gate.py + gate_audit.py（v4防伪，对抗34/34）
- engine/ state_machine.py L0→L5状态机，L1/L4/L5 interrupt签核点
- mcp/ narrow_interface.json 写作模型只有get_stage_input/submit_draft+时序规则
- policy/ gate.cedar 默认拒绝，writer禁改门/签核/自审
- intoto/ layout.template.json Zhang签Layout，CI签每站Link
- .github/workflows/gate.yml CI干净环境重算+cosign keyless签名上Rekor
- scripts/sign_pass.sh pass签名

## 分支保护配置（Zhang在GitHub设置，一次）
Settings → Branches → Add rule (main):
- Require pull request reviews: 1, Require review from Code Owners ✓
- Require status checks: gate ✓, Require branches up to date ✓
- Include administrators ✓（管理员也不能绕）
- Restrict who can push: only Zhang
- CODEOWNERS里ZHANG_GITHUB_USERNAME换成你的GitHub用户名

## 需Zhang账号步骤（停等）
1. GitHub建私有仓，把本包push上去（或给Muse仓地址+授权）
2. 按上开分支保护，改CODEOWNERS用户名
3. 首次Actions跑通后，cosign签名自动上Rekor（OIDC用GitHub身份，无需另注册）
4. E2B账号（对抗测试隔离，可选后置）
5. 确认哈希锚更新（脚本已合法变更，旧锚报警2条）

## 残余明账
签名证谁何时签了哈希，不证内容真做过；假材料靠独立外审+抽查；Zhang误批外部锚失效；口头报完成靠下一站查外部链。
