# 2026-12-06 全部已识别事项闭环总目标

状态：进行中（本地约定范围已完成，外部模型验收按用户决定暂缓）。2026-12-11 用户已明确：自行创建一次性会话完成 G01；直接操作本地 GUI 验证 G05；Claude 模型可用性所限的 G02/G03/G06 先搁置；G04 仅本地使用，不正式发布。2026-12-12 提交 `6089a15` 后，真实 HOME 部署审计、helper 同步和 LaunchAgent 核对已补齐；G01 删除与同一展开侧栏的最终态已有正向证据；2026-12-13 已在现有 `test` 项目完成 ZCode GUI 原生成功回复、双库精确删除及同一展开侧栏补验，并经 production Codex 审查入口完成原生文件工具审查；总目标仍保留明确的外部模型边界，不能宣称所有 provider 已完成验收。

## 范围与完成规则

承接 [源码盘点](2026-12-06-source-review.md)、[源码修复](2026-12-06-runtime-closure.md)、[安装验收](2026-12-06-installed-closure.md) 和 [原生终端验收](2026-12-06-native-tty-closure.md)。逐项完成实现、先失败回归、相邻场景、统一 full、必要实装及同一用户视图验收；SKIP 不当作已覆盖，外部依赖写明事实、缺口和可继续工作。

已识别的 Web/IDE、跨平台及商业许可证选择在源码盘点中明确是候选取舍，保持现有产品与许可证约定；不擅自将候选扩成新产品，不发布私有证据或凭证。涉及真实工具只在本轮自有项目与会话做受控最小验证，保护其他项目及会话；不清真实 halt 制造成功，不做不可恢复清理。

证据根：`/private/tmp/ck-all-closure-20261206-eurti_pr`。`before.patch`、`before-source.json`、`before-status.txt` 保存本轮前工作区，保留已有未提交修改。已有通过记录仍保持其历史语境，变化后的源码重跑门禁。

## 总清单

| ID | 用户结果与验收出口 | 状态 / 当前证据 |
| --- | --- | --- |
| G01 | 会话删除只处理明确自有 ID；双库、派生物、活进程和全部指针安全 | **删除验收已闭环。** 2026-12-11 三条新增回归在旧版全失败；修复后 `session-safety` 24/24。真实自有 ZCode session 精确删除，CLI 主记录、消息/用量/输入历史/运行登记及侧栏派生行清零，活动指针保护与其他 ID 保留通过。桌面创建并发送轻量消息；首轮原始报告为 `empty_model_response`，另一个自有 session 经原 ID CLI continuation 收到 assistant marker（不冒称 GUI 原生回复，也不将其他项目截图中的余额提示归为本测试原因）。随后删除两条自有记录；双库检查零残留，最终同一展开侧栏截图 `cua/129-get_window_state.png` 与 `g01-final-gui-and-double-db.json` 显示自有项目/任务缺席、其他项目仍在。测试项目在侧栏盘点前已是 deleted tombstone，故没有“删除前空项目框”的独立截图；最终可见状态已核验，不构成遗留。2026-12-13 另在已有 `test` 项目取得直接 GUI assistant marker，精确回收本次两条自有 ID，双库 53 组核对及同一展开侧栏均通过，详见本计划当日补记。dsh 没有现成物理删除路径，不新增并发不安全的清库器。|
| G02 | 四工具 TUI 即使同 cwd、多 pane、daemon/恢复也绑定准确主会话；无证据不猜 | 部分完成；Codex、OpenCode、Pi（私有 OpenCode-compatible provider）的同 cwd 双窗、新建响应和原 ID 恢复均有真实证据；Claude 真实 TUI 已启动并绑定 session，但恢复未取得 assistant 完成。独立 TUI 证据显示模型未识别及 503，不能据此确认自动恢复请求的结果；2026-12-11 另一隔离 KeyDrop 候选的一次性探针在 55 秒超时、没有原生事件/会话 ID。默认 Pi hub 仍超时。|
| G03 | 六工具 worker/review/repair 的项目/叶子用量可核对，未知费用明确，预算并发与恢复守住上限 | 部分完成；Codex 真实 production loop 的 worker/repair 为 10774/8、10848/20 tokens，均 1 request，与同叶自动账本完全一致；OpenCode 与 Pi 也有真实用量对照，费用缺回执保持 unknown；ZCode 当前结构化回执的传递/解析已补齐，真实 production headless worker 的 15972/127 tokens、1 request 与原生 turn_usage 完全一致，费用仍 unknown；dsh 无结构化 usage 时按 unknown。Claude 的有效 provider 回合尚未完成（2026-12-11 隔离候选探针 55 秒超时且无 native event/session ID），六工具整体不宣称闭环。|
| G04 | 版本化、自包含安装制品，干净环境安装、升级、回滚保留用户状态 | 按用户确认的本地范围完成：版本化自包含制品、隔离 HOME 安装/升级/回滚及状态保留已有证据。正式签名与公开发布暂不做，不再作为本次卡点；桌面与 launchd 的实际安装态独立核对 |
| G05 | 正式安装桌面真实展开/收起，等待/暂停计数对应，runner 退出刷新 | 2026-12-11 已直接操作正式安装面板：桌面定向点击后 22→540 点展开，随后观察到 22 点收起；截图与 AX 均有证据。实际暂停列表和收起计数 Codex 3/ZCode 15 可读。窗口枚举漏掉 layer 25、窗口定向点击未落地属于自动化路径限制，桌面点击可用。解锁后真实 runner 的等待新增 headless 待处理 1、暂停后时间提示消失均已观察；TERM 退出遗留 active=true 已复现并修复，真实运行后状态立即 stopped。随后已在同一正式安装面板观察到运行 headless 1，TERM 后运行项消失（83.19 秒、早于 120 秒过期兜底）；等待、暂停与退出刷新均有真实截图。自有项目已清理，其余登记原样保留 |
| G06 | 六工具真实有效配置改变后的故障恢复，原会话 ID 连续、调用有界、无凭证泄露 | 部分完成但已大幅收敛；Codex、OpenCode、dsh、Pi（私有 OpenCode-compatible provider）和 ZCode 均已取得真实 401→waiting_provider→有效配置→原 ID 自动成功回合，凭证、用户配置和自有进程清理均通过。Claude 已取得真实 401→waiting_provider，但恢复未取得 assistant 完成；独立 TUI 证据显示模型未识别及 503，无法确认有效恢复请求的结果；2026-12-11 隔离 KeyDrop 一次性探针也在 55 秒超时、未取得会话 ID；默认 Pi hub 仍未通过。|
| G07 | 当前版本受控长时任务及暂停/崩溃恢复，资源曲线、结束清理有证据 | 受控范围完成；2026-12-11 真实 ZCode worker：135 秒活动心跳（最大年龄 26.82 秒）、ck pause 1.61 秒停止；确认原生 Bash 工具 running 后 SIGKILL runner，随后原会话恢复完成两项源码提交/receipt；180 秒 idle 36 个样本，文件数 97→97、RSS 3004→3088 KB，最终锁/子进程/登记清理通过。审查器是生命周期夹具；不是通宵或六工具 endurance，真实独立审查另见 G08 |
| G08 | 至少一项实际源码交付的任务、gate、独立审查、receipt 可追溯 | 此项完成；真实候选 `75fbfbc`、gate、两轮独立真实 Codex 审查（完整捕获证据内联、均 BUGS: 0）及正常 accept 事务已核对；receipt `6664d8b85357474c96f5c5c3db772297`、队列与 journal 一致。2026-12-12 另经 production ZCode 审查入口完成一次有完整原生证据的文件工具审查：11 次 Read、1 次 Glob 全部只读成功，38.59 秒、退出 0、BUGS: 0。2026-12-13 production Codex 原生文件工具路线也已通过：3 次原生命令读取、49.94 秒、退出 0、BUGS: 0；两条路线各有独立证据，不增加历史 receipt 的审查轮数 |
| G09 | 历史 review-needed 工单逐条核对、以现有证据核销，保留真实人工暂停原因 | 已完成逐条 disposition 并追加证据；未改 queue 或现存 loop.halt，人工暂停原样保留 |
| G10 | 最终全部源码 full 齐全、SKIP 单独补证、实装匹配；文档与完整交接一致 | 最新已提交快照 `d047f5d` 于 2026-12-13 通过真实 pre-commit：64/64 检查齐全，62 pass、1 pass_with_skips、1 库存 report，零失败；`watchdog-deploy` 隔离 HOME 的 2 项部署探针 SKIP 如实保留，`keys` 为 report。`cleanup_complete=true`、无 cleanup error，64 份阶段日志及 harness 报告已留存。该文档提交前只更新验收记录，未改 runtime/test 源码；26/26 安装 runtime 文件与仓库一致，保护项目 queue/halt/session 指针未变。此前真实 HOME `watchdog-deploy` 32/32、零 SKIP，3 个已加载 LaunchAgent 参数与模板匹配；两处 helper 已备份并原子同步且服务未重启。逐项证据见本节 2026-12-12/13 补记及私有总索引。|

## 当前执行顺序

1. G01：自建真实 ZCode 会话的回合、活动指针保护和精确删除已执行；修复无外键派生记录残留，并完成 full 后提交。首轮同一侧栏“暂无任务”已实际截图；第二个补测会话已取得原 ID CLI 真实回复并精确删除，最终同一展开侧栏已验证自有项目/任务缺席、其他项目保留。dsh 原生 archive 与物理删除分开记录，不恢复已撤回的不安全清理草案。
2. G05：正式安装 App 的展开/收起、受控等待/暂停计数及真实 runner 退出刷新已有证据；保留 SIGKILL 的 120 秒过期兜底边界。
3. G02/G03/G06：Claude/default Pi hub 的模型可用性按用户决定先搁置；已验证的私有 Pi provider 保留成功证据。ZCode 本轮发现的真实用量缺口已修复并核对原生账本，不归为模型问题。
4. G07：真实模型受控长任务、暂停、实际原生工具执行中强杀恢复及 180 秒 idle 已通过，按报告时长保留边界，不追加无上限 endurance。
5. G04/G10：仅本地使用，不签名/公开发布；源码完整提交门禁、必要 helper 原子同步及本机安装态核对已完成。后续文档提交仍通过真实 full，最终结果集中到私有验收索引。

## 进度与剩余事实

- 本地约定范围的已识别缺陷修复、G01 删除、G05 桌面交互、受控 G07/G08 与 G10 实装核对已有通过证据；2026-12-13 直接 ZCode GUI 成功回复与精确清理也已补验。ZCode 和 Codex 的独立原生文件工具审查分别于 2026-12-12、2026-12-13 通过。G02/G03/G06 的 Claude/default Pi hub 外部模型验收按用户决定暂缓；通宵或六工具 endurance 未验证，保留实际受控时长边界。
- 2026-12-07 会话绑定源码快照 full：`/private/tmp/ck-closure-20261207-session-binding-final-full.json`；62/62 预计项齐全，59 pass、2 pass-with-skips、1 report，退出码文件为 0，`cleanup_complete=true`、`cleanup_errors=[]`。该快照于 22:17 结束，晚于 pane 会话绑定修改，但早于本计划续接中新增的版本制品代码/文档；不能替代最终全量验收。SKIP 为 syntax Swift 探针（工具链探针未覆盖）和隔离 HOME 下 watchdog-deploy 的两个安装态检查。
- 本计划建立时尚未将 G02–G10 记为完成。每项新增结果在此追加证据与实际结论。

### G02 原生连接证据与观察器基础（截至 2026-12-06 的进度记录；后续见本计划续接条目）

- 新增 `ck-codex-rpc.py`：逐连接关联原生 `thread/start/resume/fork` 请求与响应，切换先失效旧绑定，拒绝旁路通知、乱序旧结果、跨项目/越界路径、子会话；临时 `ephemeral` 辅助会话不替换 TUI 主会话。只产生 ID、路径与状态，不留存 RPC 正文。
- WebSocket 观察有头部/消息/待处理数量上限，支持掩码、分片、ping 与扩展长度；不支持或损坏的数据使身份失效，转发字节不变。原生 Unix relay 使用仅当前用户可访问的临时目录与 socket，退出回收连接、线程和 socket，无新增第三方依赖。
- `tests/codex-rpc-audit.py` 已自动进入清单，18 项通过。缺少观察器的首次红灯保留于 `evidence/11-codex-rpc-before.log`；临时辅助会话误替换的先失败证据为 `13-auxiliary-before.log`，完整通过为 `16-codex-rpc-complete.log`。
- 真实 Codex 0.174.0 经上述仓库实现验证：独立 server 一 pane、共享 daemon 同 cwd 两 pane，三个连接各绑定不同主 ID，并与落盘 `session_meta` 的 ID/cwd 对上；均保持绑定，辅助会话未抢占，relay 当时错误为空。显式 `--cd` 保留项目上下文。证据 `evidence/15-owned-native-rpc.json`，原生产物 `/private/tmp/ck-owned-rpc-_acv0u7x`。
- 上述原生验证使用私有 HOME 和 loopback 拒绝服务，共 6 个模型请求尝试均返回 400，没有真实 provider 调用；这是协议/身份验证，不能用作 G06 在线成功证据。较早拒绝 503 的实验产生本地重试并在清理中超时，完整失败现场保留，未当成通过。所有本轮自有探针残留进程已重核清理，见 `17-probe-process-cleanup.json`。
- **尚未接入控制器运行链**：仍须完成 generation/PID-start 的原子绑定记录、supervisor 初启与恢复、watcher/loop 共享读取及其他三工具适配。该基础不等同于 G02 完成，现有真实项目不会因新增模块自动改用此路径。

### 测试进程回收修复

- 修复 `watch-window` 非 UTF-8 命令行夹具忘记登记自建 Popen 的问题，正常结束与断言中断均由 teardown 等待回收。
- 新增生命周期回归先在原实现两分支失败（`evidence/03-watch-fixture-before.log`）；修复后完整 `watch-window` 49 项通过（`04-watch-fixture-after.log`）。这只关闭此项测试残留缺陷，不替代 G07 长时产品验收。
- 本批变化后的 quick/full 门禁继续执行；前序 58 项 full 不复用为本批通过证明。

### 本轮新增：G02 运行时接入与 G09/夹具隔离修复

- full 变更前冻结源码的实测报告 `full-rpc-report.json` 已形成终态：59 项中 loop-daily 仍失败，原因是原 provider timeline 假 tmux 每次轮询启动 Python，原 15 秒预算下两项测试 `TimeoutExpired`；其它失败项未发现。该报告不是当前源码的通过证据。
- 受控延迟复现记录 `evidence/30-provider-timeline-0.15.json`；在不改产品预算的前提下，shadow 中把固定查询夹具改为 Bash 内建，新增回归先失败 `evidence/31-provider-fixture-before.log`，修复后相邻原测试和新回归通过 `evidence/32-provider-fixture-after.log`。
- edges 夹具环境污染先失败 `evidence/23-edges-isolation-before.log`，隔离 allowlist/私有 HOME/XDG 和反污染回归在 shadow 13 项通过；已应用到当前工作区，待当前源码 quick/full 重跑。
- 新增 `ck-session.py` 和 `session-binding-audit.py`：session state 原子写、generation/attempt/owner birth/observer birth 绑定，pending/invalid 期间不猜项目最新会话；Codex 原生 relay 在独立 helper 进程中启动，恢复改写复用同一 relay，关闭时即使状态写失败也回收 helper。旧实现缺失该模块的红灯 `evidence/33-session-binding-before.log`，初版关闭顺序缺陷红灯 `evidence/35-session-transport-before.log`，14 项修复通过 `evidence/38-session-binding-recovery-after.log`。
- `codexc`/`codexc-loop` 已接入 managed Codex selector：状态存在时只读精确绑定，fake/不支持 `--remote` 的 CLI 在 supervisor 释放状态后回落既有测试发现；shadow provider supervisor 初次接入暴露这个回落竞态，修复后记录 `evidence/40-provider-supervisor-shadow-after.log`（待读取终态）。
- 新增文件尚未完成安装态和真实四工具验收；当前仍不能把 G02 记为完成。


### 2026-12-07 续接：用量归因与时钟确定性回归

- 最新 quick 报告 `/private/tmp/ck-closure-20261207-quick.json`：5/5 计划检查通过、无遗漏、退出 0、清理完成。它来自 `789d033` 的 quick 基线，不代替本次变更后的 full。
- 现源码定向报告：`/private/tmp/ck-closure-20261207-final-usage.json`（10 项）、`final-provider-headless.json`（34 项）、`final-interaction.json`（8 项）全部通过；此前的 session-binding 19、codex-rpc 18、session-safety 19、review-leaf 22、install-deps 5 项也在本轮运行通过，报告为同目录 `session-binding.json`、`codex-rpc.json`、`session-safety.json`、`review-leaf.json`、`install-deps.json`。
- G03 新增行为：`codexc-headless` 将账本归因与 provider-recovery 资格分离；只按精确 CLI 可执行名识别 Codex/Claude/Pi/OpenCode/ZCode/dsh，ZCode/dsh wrapper 继续要求精确已知入口；自定义/复合 shell 命令不猜，显式 `CK_USAGE_TOOL` 可声明工具，非法声明会在启动 worker 前拒绝。phase 继续保留 worker/repair，review 路径仍由 review-leaf 记账。成本缺值仍为 `null + cost_status=unknown`，不伪报为零。
- 先失败证据：`/private/tmp/ck-usage-attribution-before/red.log` 与 `result.txt` 用 HEAD 版本的 `codexc-headless` 执行新增审计，十种归因情形均因缺少精确账本工具分类而失败；当前实现的同一测试和 headless 实际记账（含 repair phase、token markers、未知费用）通过，完整 provider-headless 审计 34/34 通过。
- edges 的首次单套件报告 `/private/tmp/ck-closure-20261207-edges-1.json` 在本地 **2026-12-07 09:00 +08:00** 失败于 `test_watchdog_daily_revive_limit`：测试沿用工作日 23:00–09:00 的真实默认窗口，恰在 09:00 关闭边界运行，产品按设计跳过复燃，预算分支没有执行；失败日志明确只有预置的两条记录。不是产品复燃预算失败。夹具现显式设置 `CODEXC_ACTIVE_WINDOW=''`（文档约定的禁用/全时测试模式），不改产品时间规则；目标测试单项通过，随后 edges 13 项连续 5/5 全绿，报告 `/private/tmp/ck-closure-20261207-edges-after-{1..5}.json`。
- 工作区和实装保护：本轮未写 `.codingkeeper/queue.md`、`loop.halt`、`status.json`，未改变真实 runner/provider/session 指针，未发真实模型请求；仓库既有修改全部保留。
- G03 仍未完成：多数真实 provider 输出当前没有向统一账本提供 token/cost 结构化回执，因此行会如实标 unknown；普通 TUI 人工对话不在本次 headless 记账范围。需分别补 provider 原生 usage 解析/调用次数语义、TUI 会话记账和真实六工具验收，不可仅凭模拟 marker 关闭。
- G02 仍未完成：本轮没有新增 Claude/Pi/OpenCode 的 pane/session 协议绑定；Codex 成功结果不能外推其余工具。
- 本组源码的 `tests/run-all --profile full` 已于 2026-12-07 执行，结果及真实安装复核见下文；G10 因实装漂移保持未关闭。


### 2026-12-07：full 汇总、历史工单核销与实装复核

- Full 报告：`/private/tmp/ck-closure-answer-20261207-full.json`，对应当前工作区源码（报告 revision 字段为基线 `789d033bf5848ce40fde5bdd73fe13b0728759a4`，修改均未提交）。61/61 检查齐全、58 pass、2 pass_with_skips、1 keys report，0 missing、退出 0、`cleanup_complete=true`。`keys` 是报告型阶段，不代表真实模型回合。
- 两类 SKIP 单独核对：Swift 冷启动 AppKit 探针 90 秒超时；当前完整 Swift 源码 `desktop/CodingKeeperBar.swift` 用本机 `swiftc -module-cache-path /private/tmp/ck-tests-1j_mj2ii/swift-cache -typecheck` 退出 0，耗时 1.01 秒，源码 SHA-256 为 `ac7053fae4a9666b466c714af26b9e29b7dfc3e6e4e5f8eb132e6c800eda21e6`，结构化记录在 `/private/tmp/ck-closure-20261207-swift-typecheck.json`。这证明源码可 typecheck，不宣称冷缓存探针/工具链环境或 GUI 已验收。`watchdog-deploy` 在隔离 HOME 下跳过两个“当前安装副本”探针；该隔离结果不证明真实安装同步。
- 真实 HOME 的 `python3 tests/watchdog-deploy-audit.py -v` 随后发现当前安装漂移：`~/.codingkeeper/bin` 缺 `ck-codex-rpc.py`、`ck-session.py`、`ck-usage.py`，`ck-tool-supervisor.py` 与当前源码内容不同。此前 2026-12-06 的 23 文件安装通过记录只代表当时源码；当前源码新增/变更后须重新备份、原子部署并核对 launchd，故 G01/G10 未关闭。源码入口 `.codex/bin/codexc` 是指向仓库的软链，但同目录也缺上述三个新 helper，真实 Codex 启动因此还未证明 managed binding 在已安装入口可用。没有在此轮执行安装：`com.codingkeeper.watchdog` 仍运行，发布脚本会重新加载三项 launchd job；应待本批代码变更冻结后按 RELEASE 清单集中部署。
- 历史 7 项的 disposition 已逐条复核：`watchdog-deploy-001`（安装器装后加载参数验证已有回归；最新 real-HOME 复核发现的是后续新增 helper 的安装漂移，作为 G01/G10 当前问题继续跟进）；`evidence-001`（保留策略与 GC 已有实现及 audit）；`log-001`（全局日志目录与迁移 helper 已实现且 audit 通过）；`env-001`（当前完整 Swift 源码在同机 typecheck 通过，未改系统工具链；冷缓存 90 秒探针 SKIP 保留）；`watch-window-001`（注册表路径修复已在源码且相应回归通过）；`edges-zcode-001`（edges 13 项此前连续 5 轮通过，本轮 full 再通过）；`fd-inherit-001`（真实 watchdog/文件描述符回归在本轮 full 通过）。实际 `.codingkeeper/queue.md` 与 `loop.halt` 均未修改；当前 halt 的人工原因仍保留，未据此宣称 runner 恢复。
- UI 实机尝试通过 CUA 后台启动已安装菜单栏 App，系统层返回进程已运行但无可寻址窗口；当前驱动拒绝以窗口目标操作，未使用前台/桌面点击替代。不能把此前状态计数截图视为展开/收起、逐项计数或退出刷新通过。该限制与 G05 的目标证据分开。后台验证实例 PID 6911 未能由当前驱动正常关闭，仍持有 `desktop-instance.lock`；在用户通过正常 UI 关闭此实例前，不应再次启动同一桌面 App。
- 本轮没有安装、重新加载服务、调用真实模型、修改真实 queue/halt/status/session pointer。全量门禁的隔离清理已完成。


### 2026-12-07：安装时保护活动桌面进程（进行中）

- 续接只读复核确认已安装 `CodingKeeperBar` PID 6911 仍运行，watchdog PID 50623 正在运行；`install.sh` 原先无条件尝试编译并写入同一路径。没有终止/重启该 App，也没有原地覆盖运行文件。
- 为安全推进 CLI/runtime 实装同步，新增 `install.sh --no-desktop`，安装 CLI 入口但明确跳过 `swiftc`；与 `--with-tmux` 可组合，未知参数拒绝。先失败回归记录在本轮终端日志（旧实现实际调用 fake swiftc），实现后 `python3 tests/install-deps-audit.py -v` 6/6 通过，`bash -n install.sh` 与 `git diff --check` 通过。
- 同步更新发布指南和未发布变更说明。下一步：重跑当前源码 full；生成 `/private/tmp` 下的新安装备份/状态快照；用 `--no-desktop` 更新 `.codex/bin` 后运行 watchdog 原子部署并核对真实 launchd；真实桌面 UI 仍必须等用户正常关闭 PID 6911 后再由用户视图验收。

### 2026-12-07：当前源码 full 与 watchdog 安全实装同步

- 定向 `python3 tests/usage-audit.py -v`：12/12 通过。其后冻结当前源码运行 `tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-closure-20261207-usage-full.json`：退出 0，61/61 expected checks 齐全，59 pass、1 pass_with_skips、1 report，`missing_checks=[]`、`cleanup_errors=[]`、`cleanup_complete=true`。唯一 SKIP 是 `watchdog-deploy` 在隔离 HOME 中有意跳过的两个“已安装副本/已安装 plist”探针；`keys` 为离线报告阶段，不是真实模型回合。报告 artifacts：`/private/tmp/ck-tests-39gh7wav`。整轮耗时约 26 分钟；四工具 fake-TUI 集成、headless 集成、fault injection、conformance、docs 均通过。没有在 full 运行中编辑被测源码。
- 为补充隔离 HOME 的安装态 SKIP，先备份已安装运行目录及三份 plist/launchd 快照：`/private/tmp/ck-installed-backup-20261207-1405`（788 KB）。`./install.sh --no-desktop` 成功，明确跳过菜单栏二进制构建，未改写现有桌面程序或 `~/.tmux.conf`。
- watchdog 源码声明每轮 5 分钟。停服务前观察到该轮心跳 `14:02:35`、巡检日志末尾 `14:02:40`，进程 50623 的唯一子进程是 `sleep 300`；确认巡检结束后才 `launchctl bootout gui/$(id -u)/com.codingkeeper.watchdog`，进程干净退出。随后运行 `packaging/install-watchdog.sh`，三个 launchd job（watchdog、daily、watchdog-alive）均 bootstrap 成功且加载参数与 plist 一致；新 watchdog 进程 PID 6474，`14:06:37` 心跳更新。
- 真实 HOME `python3 tests/watchdog-deploy-audit.py -v`：32/32 通过、无 skip。另逐项比较 `~/.codingkeeper/bin` 中 burn-watch、codexc-daily、全部 ck-*.py/ck-*.sh，共 26 个 runtime 文件与源码字节相同、0 漂移；`~/.codex/bin/ck-codex-rpc.py`、`ck-session.py`、`ck-usage.py` 均可解析到仓库真源；三个 launchd 参数语义通过脚本校验。安装入口 `~/.codex/bin/codexc -h` 与 `ck-usage.py --help` 均退出 0。
- 本轮没有调用真实模型，没有改 queue、loop.halt、status、session pointer，也未终止或覆盖仍运行的桌面 PID 6911。真实桌面交互、provider 在线/恢复、长时任务与真实交付仍不因本轮 full 或安装通过而关闭。
- G01 的当前 runtime 漂移项已消除，但真实用户会话删除及双库/派生物端到端场景仍未执行；G10 的这份源码快照 full 与实装已核验，最终 G10 需待后续源码冻结后再跑末轮门禁。下一个可独立推进项仍是 G02 非 Codex TUI 的确定性会话绑定；不能将四工具 fake 集成误写为四工具会话身份已闭环。


### 2026-12-07：pane 归属历史回退与审计时段夹具修复

- `loop-daily` 直接运行的三个空 stdout 失败已复现。状态现场为 `waiting_window`；移除三个继承的 `CODEX_*` 变量仍失败，故不是这些变量导致。根因是审计夹具继承产品工作日默认时段，未进入目标回合逻辑。夹具显式设 `CODEXC_ACTIVE_WINDOW=''` 后，直接运行 38/38 通过；产品时段规则未改。
- `ck-watcher.py --project-rollout` 在调用方给定 pane PID 却没有打开文件证据时拒绝目录历史回退。相邻 Codex `--codex-rollout` 同样修复空候选被 `or None` 转回全目录查询、空 pane PID 被当成未指定的问题；`codexc` watcher 的无证据目录回退一并移除。未指定 pane 的唯一项目查询继续保留。
- 先失败证据：`/private/tmp/ck-pane-source-before.log`（watcher 将唯一历史会话误归给当前 pane）、`/private/tmp/ck-pane-empty-owner-before.log`（空 PID 仍返回历史）。修复后 `pane-rollout` 5/5、`codex-watch` 14/14、`startup` 23/23、相邻 `tool-watchers` 6/6 通过。成功夹具提供进程打开文件证据；覆盖多主会话、其他项目、子会话、FIFO、符号链接、旧会话、无效/空 owner 和 429/quota 发送路径。
- 本次仅关闭“无 pane 证据误用唯一历史文件”缺陷，不关闭 G02 的非 Codex 原生确定性绑定缺口。以下将冻结最新源码执行 full；以前 61 项的 full 与安装记录不覆盖这些新变更，当前 runtime `ck-watcher.py` 须待本轮 full 后原子同步。

### 2026-12-07：复核 pane-full 失败并修正审计夹具

- 最新 pane 源码 full 报告 `/private/tmp/ck-closure-20261207-pane-full.json` 完成 62/62 项，但退出 1：burn-runtime、codex-watch、loop-daily、provider-supervisor 四套件失败；因此此前 61 项 full 不能代表这批源码已通过。
- `burn-runtime` 的人工 halt 测试用固定 1 秒与 worker 子进程竞争，失败现场没有生成 `orphan.pid`，无法证明被测 worker 已经启动。改为先等待 worker 写出 PID 就绪标记、再触发 halt；保留 rc=125 和整组进程已回收断言。isolated 全套 20/20 通过。
- `loop-daily` 的历史会话发现夹具把项目路径同时作为 pane PID 返回，后来又改成空 PID；两者都不是“有 pane 身份且打开文件可证明”的有效夹具。现在由私有 `lsof` fixture 明确提供旧但仍活动的目标主会话文件，并用有效形状的 pane owner，验证不能因 mtime 排序丢弃它；产品仍对已提供 pane 但无文件证据的情况 fail-closed。isolated 全套 38/38 通过。
- `provider-supervisor` 的五项私有 TUI 验收没有让 fake CLI 持有自己的 session 文件，和当前要求的 pane 进程打开文件证据不符，导致 watcher 找不到会话、快照 race hook 无法命中。fake CLI 现在在私有测试进程内保持对应 session 文件打开，提供真实 lsof 可观察的归属证据；五个原失败用例及 full 34/34 isolated audit 通过。不会放宽产品发现策略。
- `codex-watch` 在本次 full 中一次失败（loop 路径空结果）；源码未改。随后直接运行 14/14 通过，隔离 harness 15/15 通过；仍以接下来的完整 full 是否复现为最终门禁，不单凭定向结果销项。
- 修复现场与验证：`/private/tmp/ck-tests-3e2ndhlz` 是失败 full 产物；`/private/tmp/ck-closure-20261207-repair-audits.json`（burn-runtime 20、codex-watch 15、loop-daily 38、provider-supervisor 34，全通过）；`/private/tmp/ck-closure-20261207-pane-fixtures.json`（codex-watch 14、loop-daily 38、pane-rollout 5，全通过）。full 尚待当前源码冻结后重跑；尚未进行安装态同步或真实桌面/真实 provider 验收。


### 2026-12-07：修复后完整源码门禁

- `/private/tmp/ck-closure-20261207-closed-full.json` 对应当前冻结工作区源码：62/62 expected checks 齐全，59 `pass`、2 `pass_with_skips`、1 `report`，`missing_checks=[]`、退出 0、`cleanup_complete=true`、`cleanup_errors=[]`。`audit burn-runtime` 20、`codex-watch` 14、`loop-daily` 38、`provider-supervisor` 34、`pane-rollout` 5 全部通过；四工具 fake TUI、headless integration、fault injection、conformance 和 docs 均通过。报告 revision 字段是未提交工作区的基线 `789d033...`，门禁验证的是当时工作区文件，不应误读为该 commit 已含这些修改。
- 两个 `pass_with_skips`：syntax 的 Swift trivial probe 被系统 SIGKILL，导致该冷探针 SKIP；门禁结束后以 `swiftc -module-cache-path /private/tmp/ck-tests-qalk032o/swift-cache -typecheck desktop/CodingKeeperBar.swift` 补证退出 0，源码 SHA-256 `ac7053fae4a9666b466c714af26b9e29b7dfc3e6e4e5f8eb132e6c800eda21e6`。这只证明该 Swift 源码可 typecheck，不证明 GUI/冷启动探针。`watchdog-deploy` 在隔离 HOME 有意跳过 2 个已安装副本/plist 检查，必须实装态补证。`keys` 为离线库存报告，不是真实模型回合。
- full 期间没有编辑被测文件。没有调用真实模型、执行真实会话删除或改真实 queue/halt/status/session pointer，也未操作桌面 UI。真实安装仍由 watchdog PID 6474 使用；检查时 `watchdog.heartbeat` 为 2026-12-07 17:11:04 +0800，PID 的唯一子进程为 `sleep 300`，launchd 状态为 running。下一步如更新运行副本，必须在该巡检轮结束后再安全替换，并重新核对 runtime/plist；后续源码变更未冻结前不把 G10 关闭。

### 2026-12-07：OpenCode pane/session 精确绑定一项收敛

- 根因：`codexc-loop::find_rollout_opencode` 只按项目目录查询 `session_v2`；仅有一条历史记录时，它把旧 session 当成当前 pane。隔离复现日志 `/private/tmp/ck-closure-20261207-opencode-before.log` 显示该错误选择，新增回归在旧实现下失败。
- 修复：新受管 OpenCode TUI 在启动前生成 `ses_<随机>` 精确 ID，传入 CLI 的 `--session`，并原子记录在 supervisor 控制状态中。watcher 校验 tool/pane/owner/物理项目/generation、supervisor 进程、session ID 及 SQLite 项目归属；新 ID 尚未落库时只因本 supervisor 明确分配才允许 pending。显式 `--session` 必须先在本项目数据库中核实；无 ID `--continue`/`-c` 不绑定且 provider event 被拒绝，现场保留。
- 回归：旧实现红灯 `test_opencode_watcher_does_not_bind_the_only_historical_project_session`；新增精确 generation、跨项目 ID、特殊数据库路径、新 TUI 唯一 ID、无 ID continue fail-closed 和错 session event 拒绝断言。定向通过：上述 loop-daily 四项、provider-supervisor 三项（新 TUI、错事件、continue）；真实 CLI 版本/help 只确认参数能力，未启动真实 TUI 或模型。
- 本轮源码变更后完整 `tests/run-all --profile full` 尚待运行；Codex/Claude/Pi 的统一代际 session binding、真实在线恢复和 G01/G03-G10 仍未因此关闭。没有同步安装副本或操作桌面/launchd。

### 2026-12-07：OpenCode 绑定回归与重新验收

- 前一轮 full `/private/tmp/ck-closure-20261207-opencode-full.json` 已终态 `failed`：62/62 checks 齐全，59 pass、1 pass_with_skips、1 fail、1 report，cleanup 完成。唯一失败是 `integration opencode`。根因是集成 harness 仍把“空 rollout 配置 + 项目唯一历史 session”作为自动发现机制；这与本轮 pane/session 安全收紧互相矛盾，多个场景因此无完成事件。失败原始日志保留于 `/private/tmp/ck-tests-mj30opdf/integration-opencode.log`。
- 以原失败流程为证据修正 `codexc-loop` 内置 integration fixture：OpenCode 任务生命周期场景显式使用夹具创建的 `ses_scratch`，不再要求生产 watcher 猜历史 ID。生产发现仍须经当前 pane generation 的 supervisor 精确绑定。相邻 Codex/Claude/Pi/Headless 不改。
- 修复后的 `tests/run-all integration --keep-artifacts --report /private/tmp/ck-closure-20261207-opencode-integration-repair.json` 完整通过 5/5（四工具 TUI + headless），退出 0；OpenCode integration 15 个情景通过，日志 `/private/tmp/ck-tests-_bwx0aza/integration-opencode.log`。该 targeted run 不替代 fresh full。
- 当前机 OpenCode v2.0.32 的隔离 TUI probe `/private/tmp/ck-opencode-native-0jbrplp8` 及 `/private/tmp/ck-opencode-native-czl24wj9` 确认 supervisor 预分配 `ses_<uuid>` 并成功启动真实 CLI/UI；没有发送 Enter 或 prompt。但私有数据库在检查窗口内没有该 ID 的 session 行，因此“新 ID 首次交互后真实落库/续接”仍未证实；TUI 被停止后 control 状态清理成功。不能把 help 能力与 UI 启动写作真实 session 闭环。
- 此后需对当前源码快照重跑 full，核实全部 62 项、SKIP、清理和完整报告；再通过完全本地、隔离的 provider/可控输入验证新 ID 落库，或者保留该真实协议边界并继续改进。没有调用在线模型、修改真实队列/halt/session pointer 或安装运行副本。

### 2026-12-07：Claude/Pi/OpenCode 的 pane 会话发现接续

- 在先前 OpenCode 精确绑定基础上补齐 Claude/Pi：`ck-tool-supervisor.py` 为无显式历史身份的新受管 TUI 分配 UUID，通过 `--session-id` 启动并原子记录 `session_id/session_pending`；明确 `--session-id`、Claude `--resume <id>`、Pi `--session/--resume` 保留用户指定身份；无 ID 的 `--continue/-c` 不绑定；非交互 `--print/-p` 不分配 TUI 身份。
- provider event 对 Claude/Pi 只接受当前项目专属 transcript/session header 中同时匹配 session ID 与物理项目的来源。`ck-watcher.py --managed-file-rollout` 核验工具、pane、owner、物理项目、generation、活 supervisor 与精确 session，拒绝旧代际、重复命中或未物化身份；`codexc-loop` 在存在 supervisor 控制状态时禁止回退猜测。OpenCode watcher 所需的 `CK_PROVIDER_GENERATION` 现在由 detached watcher launcher 显式传递。
- 新增/扩充永久回归：Claude/Pi 新 TUI UUID 注入、无 ID continue fail-closed、错误来源不能改写事件、精确来源允许恢复、 managed watcher 同项目多历史记录仍选精确 ID，及 detached OpenCode watcher 收到代际。旧实现阶段的测试失败输出已由本轮执行记录观察到（缺少启动 ID、错误 session event 被接受、无 managed selector）；新实现对应定向回归通过。
- 验证：`tests/provider-supervisor-audit.py` 最近一次全套 43 项通过；其后加的 non-interactive 分支定向通过，当前全套重跑由本轮 full 覆盖。`tests/loop-daily-audit.py` 42 项通过（含 Claude/Pi 精确 generation 发现与 OpenCode 特殊数据库路径），`session-binding-audit.py` 20 项、`pane-rollout-audit.py` 5 项通过；`bash -n`、Python compile 与 `git diff --check` 通过。一次并行压力下 loop-daily 出现既有 slow-git fixture timeout，之后修正 OpenCode 假 tmux 对临时 HOME symlink 的路径环境后，单独全套 42/42 通过；未删超时断言。
- 真实在线 provider、Claude/Pi 实际 TUI 的首次 transcript 落盘，以及当前真实 OpenCode 恢复时 watcher 对同一 pane 的用户视图确认仍未做。本轮未发模型请求、未安装或重载服务、未改真实队列/halt/session pointer；G02 仍是部分完成，最终 full 与真实安装态仍待验。

### 2026-12-07：版本化源码制品与隔离安装/回滚

- 新增 `packaging/release.py`，提供 `build / verify / install / list / rollback`：从当前工作树生成版本化 tar.gz，manifest 记录 `VERSION`、Git revision、源码树 SHA-256、逐文件 SHA-256/长度/权限；排除 Git 元数据、Keeper 状态、数据库、构建缓存、日志和 dist。校验拒绝路径穿越、链接、重复路径、大小超限、清单不一致和篡改；安装到 `~/.codingkeeper/releases/<release-id>` 并保留历史，CLI 默认不覆盖桌面、不改 tmux、不重载 launchd。升级或回滚的安装/状态提交失败会尝试重新激活原版本。
- 新增 `tests/release-audit.py`，9/9 通过，报告 `/private/tmp/ck-release-audit-20261207.json`；涵盖 archive 和 manifest 篡改、危险路径、权限保留、当前状态排除、升级/回滚、两类失败恢复与用户队列不变。nested payload 回归先证明树摘要排序错误，原实现失败 4 项；按路径稳定排序后同套件通过。docs suite 报告 `/private/tmp/ck-release-docs-20261207.json`，5/5 通过。
- 完整工作树 archive：`/private/tmp/ck-release-final-20261207/codingkeeper-2.1.0-789d033bf584-91b2b13fa457.tar.gz`，189 个文件；build 自检及独立 verify 均通过，SHA-256 `2908dc4c37161e303af585d5060ade29d6c0b2ff088b81c73d3f21f31bb4f09f`。release ID 同时覆盖未提交的精确源码树摘要，不应误读为 HEAD 内容。
- 在隔离 HOME `/private/tmp/ck-release-real-install.11i5Lc` 中用实际完整 archive 与真实仓库 `install.sh` 验证 clean install；`codexc`、`ck-usage.py`、`ck-codex-rpc.py` 解析到版本目录，执行 CLI `--help` 成功。随后从该 archive 制作仅递增 `VERSION` 的 2.1.1 候选，按同一真实 installer 执行 upgrade，再运行 release rollback 回到原版本；两步的当前入口与 history 都一致，预置 `.codingkeeper/queue.md` 全程字节内容不变。命令摘要和产物见 `/private/tmp/ck-release-final-20261207/{build.json,verify.json,install-v1.log,build-upgrade.json,install-v2.log,rollback.log,installed-cli-help.txt}`。
- SHA-256 sidecar 提供完整性检查，不是作者签名；当前实现是本地源码制品与 CLI 安装/激活，不等于公开发布、正式 HOME 部署、桌面更新或 launchd/watchdog 升级。首次安装若底层 `install.sh` 在局部写入后异常退出，没有旧版本可恢复；发布指南明确要求检查 `~/.codex/bin`，不宣称目录级原子事务。公开签名/托管发布与真实服务部署仍未完成。

### 2026-12-07：会话绑定 full 终态确认

- `/private/tmp/ck-closure-20261207-session-binding-final-full.json` 现为终态 `passed_with_skips`，62/62 checks 完整；59 `pass`、2 `pass_with_skips`、1 `report`，退出码 `/private/tmp/ck-closure-20261207-session-binding-final-full.exit` 为 `0`，`cleanup_complete=true`、`cleanup_errors=[]`。四工具 TUI、headless、fault injection、conformance、docs 全通过；保留的两个 SKIP 为 syntax Swift 工具链探针未覆盖与隔离 HOME 下 watchdog-deploy 的两项安装态跳过；`keys` 仅库存报告。
- 该 full 冻结在版本制品代码/文档落地之前，故只关闭当时 pane/session binding 源码快照门禁；release-audit 和随后的文档变更仍需完整门禁。


### 2026-12-07：release 后当前源码 full 与真实安装差异

- `python3 tests/release-audit.py`：9/9 通过；计划文档更新后的 `tests/run-all --suite docs`：5/5 通过，报告 `/private/tmp/ck-tests-tkckpf19/report.json`。
- 版本化制品代码与计划文档变更后的 full 报告：`/private/tmp/ck-complete-closure-20261207-full.json`。`tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-complete-closure-20261207-full.json` 退出 0；63/63 预期检查齐全、60 `pass`、2 `pass_with_skips`、1 `report`、`missing_checks=[]`、`cleanup_complete=true`、`cleanup_errors=[]`。50 个 audit suites、四工具并行隔离集成、headless integration、fault injection、conformance、docs 均通过；keys 仅报告配置状态，不发真实模型回合。
- Full 中 Swift 冷启动 trivial 探针超时并被如实记录为 SKIP；空闲后 `SWIFT_GATE_PROBE_TIMEOUT=180 tests/swift-gate.sh --probe-only` 退出 0，继而 `SWIFT_GATE_PROBE_TIMEOUT=180 tests/run-all syntax` 全部通过（报告 `/private/tmp/ck-tests-dzc0efax/report.json`，无 SKIP）。这补充了当前 Swift 工具链可用证据，但不改写 full 当时的 SKIP。
- 隔离 HOME 下 watchdog-deploy 的两项“当前安装副本”检查按设计跳过。对真实 HOME 只读重跑安装探针：`test_installed_plist_matches_packaging_if_present` 通过；`test_runtime_copy_matches_repo_if_present` 失败，精确发现 `~/.codingkeeper/bin/ck-tool-supervisor.py` 与 `ck-watcher.py` 两个文件漂移。全文件只读比较未发现其它缺失/漂移。尚未复制/安装或 bootout/bootstrap launchd，因此不能宣称 runtime 已同步。
- 本轮结束复核中正式 watchdog PID 6474、CodingKeeperBar PID 6911、watcher/runner PID 2071/1962/2145 仍存活；full 的隔离临时进程与四个 TUI 集成夹具已清理。未动真实 queue、halt、状态指针、runner 或服务。
- CodingKeeperBar 进程在运行，但对其 PID 的 `list_windows` 返回空窗口集；未展开/收起菜单栏面板，故 G05 的计数对照和 runner 退出刷新仍未验收。G06 真实在线恢复、G07 受控长时运行、G08 实际源码交付 receipt 及 G01 实际数据删除场景仍未完成。本节只记录源码门禁与当前差异，不关闭整体目标。


### 2026-12-08：G01 隔离删除验收、runtime 同步与真实交付尝试

- 当前完整源码报告 `/private/tmp/ck-tui-usage-full-20261208.json` 为终态 `passed_with_skips`：64/64 checks，62 `pass`、1 `pass_with_skips`、1 `report`，`missing_checks=[]`、退出码 0、`cleanup_complete=true`、`cleanup_errors=[]`。唯一 SKIP 项是隔离 HOME 的 `watchdog-deploy` 两个真实安装探针；`keys` 为 report。该报告包含本轮之前的源码快照，未因本记录文档更新而改变。
- 真实 HOME `watchdog-deploy` 初次复核 32 项中 `test_runtime_copy_matches_repo_if_present` 发现 `ck-usage.py` 漂移；保留该失败结果后，按发布脚本原子复制并重载 watchdog/daily/watchdog-alive 三个 LaunchAgent。`packaging/install-watchdog.sh` 输出三项加载参数核验通过；此后 `python3 tests/watchdog-deploy-audit.py -q` 32/32 通过，`ck-tool-supervisor.py`、`ck-watcher.py`、`ck-codex-rpc.py`、`ck-session.py`、`ck-usage.py`、`ck-zcode-cleanup.py` 等运行副本与源码字节匹配。当前 watchdog 状态为 running，实际入口仍指向 `~/.codingkeeper/bin/burn-watch.sh`。本次没有重建正在运行的桌面二进制。
- `python3 tests/session-safety-audit.py -q` 19/19 通过。隔离 HOME 的真实 helper 调用证据 `/private/tmp/ck-g01-live-delete-20261208.json`：明确登记的 `sess_g01_owned` 在项目 active pointer 存在时两库及 message/part/session_entry/model_usage 子表全保留；移除该隔离 pointer 后精确删除 CLI 行、外键子表及 sidebar `tasks` 行。另一个显式登记的 `sess_g01_live` 在 owner PID 仍存活时清理以非零退出并保留两库记录，owner 结束后 sweep 成功回收。该证据是隔离 HOME/SQLite 世界，不是当前用户会话的删除或同一 GUI 列表验证；没有删除任何真实 HOME 会话，也没有验证 dsh 投影缓存/成员清理，所以 G01 仍部分完成。
- G08 先以确定性假 worker/reviewer 在一次性临时 Git 项目执行完整 `queue → worker → gate → candidate verify → 独立 reviewer 进程 → receipt/journal/queue`，脚本证据 `/private/tmp/ck-g08-delivery-20261208.json` 所有断言通过；此项只证明本地事务接线，不能充当真实模型任务或真实独立审查。
- 随后在隔离 HOME 的另一个临时 Git 项目调用真实 Codex CLI。第一轮夹具遗漏 Git baseline，`ck-leaf` 正确 fail-closed，未发模型调用。补齐基线后真实 worker 修改临时项目 `greeting.py`，单测通过，但本机隔离环境拒绝 `.git/index.lock` 写入，worker 明确返回 BLOCKED；无 commit、gate/review receipt 或 acceptance journal。证据 `/private/tmp/ck-g08-real-delivery-20261208-retry-2.json` 及其临时项目，不触及仓库或用户项目。
- 为排除用户 CLI 配置影响，第二次真实尝试采用 `--ignore-user-config`、仅临时 `.git` writable、临时 HOME 和 ephemeral 会话；worker 两次达到 240 秒超时且无验收，随后仅终止本轮自有 runner。结果 `/private/tmp/ck-g08-real-delivery-20261208-retry-3.json`，退出 143、无 receipt/journal；之后未发现该 runner、Codex CLI 或 review supervisor 残留进程。该路径未关闭 G08，也不代表真实在线 provider 故障恢复已经通过。
- G05 只读桌面发现：PID 6911 的 CodingKeeperBar 进程仍存活，但 `cua-driver list_windows --pid 6911` 返回空窗口；同一时段桌面快照显示另一项自动化正在控制前台。未激活应用、未点击菜单栏或打断该自动化。因此展开/收起、各计数对应及 runner 退出刷新仍未验收；待空闲桌面重新执行窗口发现与同一用户视图检查。
- 源码未修改；本轮只更新本计划。未改真实 `queue.md`、`loop.halt`、`status.json`、会话指针或真实 ZCode/dsh 数据库。整体 G01–G10 仍未闭环；下一步优先处理在线真实交付的 `.git` 写权限/隔离约束与无前台自动化时的 G05 用户视图，随后按 G02/G03/G06/G07 的真实工具边界继续补证。


### 2026-12-08：G08 `.git` 写入根因核实

- 只读检查首轮隔离项目的 worker transcript，确认 `greet(name)` 已实现、单测与 `git diff --check` 通过；随后 Codex CLI 在 `workspace-write` 模式执行 `git add` / `git commit`，明确因 `Operation not permitted` 无法创建该临时项目的 `.git/index.lock`，故返回 `TASK_RESULT: BLOCKED`。原先“本机隔离环境/宿主文件系统拒绝写入”的归因不精确：这是该 worker 的 Codex `workspace-write` 沙箱边界。
- 在保留的临时项目中只做无持久改动的 `.git` 目录写探针；另在新建的一次性 Git 项目中由当前宿主 shell 实际执行 `git add` 与 `git commit`，均成功。该结果排除一般宿主 ACL/文件权限问题，但不代替 Codex sandbox 内写入验收。
- 第二轮 transcript 显示即使将临时 `.git` 目录加入可写范围，Codex 仍在 worker 执行前连续重连，HTTPS fallback 请求超时；runner 按 240 秒上限停止，未产生源码交付或验收记录。因此这不是新一轮 `.git` 失败，也不应在相同传输状态下重复长超时。
- 当前未改任何 G08 临时项目内容、真实项目、队列、暂停标记或用户会话；没有启动新的模型调用。下一次真实闭环应先有可观测的 provider 连通性，再在一次性项目中选择能明确授权该临时 `.git` 写入的隔离配置，并捕获完整 worker/reviewer transcript、gate、receipt 与 journal。此前仍不能把 G08 标为完成。


### 2026-12-08：G08 候选 gate 完成、独立审查超时；补审查退出清理

- 从首轮真实 Codex worker 留下的活动叶子继续；先验证 `.git` 写入阻断来自 worker 的 `workspace-write` 沙箱，而非主机权限。只在一次性项目内提交 worker 已实现的 `greeting.py`（commit `75fbfbc062ba725945acc6804e70b1d223746ddd`），candidate manifest 对比 baseline 仅有该文件变化；现有单测和项目 gate 各通过，候选指纹复核一致。未改本仓库源码内容或任何用户项目。
- 启动真实 Codex CLI 的全新 `--ephemeral`、`read-only` reviewer，且由本轮专属进程组监督，180 秒硬上限到期后以 SIGTERM 停止；没有产生最终回答，故不解析 BUGS 裁定，也未运行 accept。临时项目 queue 仍未勾选、journal 无该 receipt，G08 仍未完成；隔离项目 `loop.halt` 已写入明确超时原因，避免重新自动执行。简要证据 `/private/tmp/ck-g08-real-delivery-review-20261208.json`。审查中断遗留的唯一 `codexc-review-*` 临时目录已按精确路径清理，未保留其部分输出。
- 该中断暴露另一个可复现生命周期缺陷：`codexc-review-leaf` 默认 SIGTERM 退出会跳过 `TemporaryDirectory` 上下文清理，可能遗留 reviewer 提示与部分输出。`tests/review-leaf-audit.py` 新增 fake Codex 阻塞回归，旧实现 23 项中失败 1 项；适配器现将 SIGTERM 转成 `SystemExit`，令既有子进程回收和临时目录 finally 正常执行。修复后该审计 23/23 通过，包含与受管进程组 50ms TERM escalation 宽限期一致的清理断言。当前源码与本文档冻结后运行 `tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-g08-review-cleanup-full-20261208.json`：退出 0，64/64 checks 齐全，62 pass、1 pass-with-skips、1 report，`missing_checks=[]`、`cleanup_complete=true`、`cleanup_errors=[]`。唯一 SKIP 是隔离 HOME 下 `watchdog-deploy` 的 2 项安装态检查；keys 为库存 report，不是真实服务验收。
- Full 之后未再改产品源码；仅把 SIGTERM 临时目录回归扩展为 Codex 与 ZCode 两条 lane，并更新本计划的结果记录。扩展后的 `python3 tests/review-leaf-audit.py -q` 为 23/23，`tests/run-all --suite docs` 为 5/5；真实 HOME 下 `python3 tests/watchdog-deploy-audit.py -q` 为 32/32。`~/.codex/bin/codexc-review-leaf` 是指向当前仓库文件的 symlink，SHA-256 一致；本轮未重启 launchd，也未重建桌面二进制。上述源码/部署检查不改变 G08 的无裁定事实。


### 2026-12-08：当前源码冻结后的最终 full 与剩余外部边界

- 在当前工作区最后一次源码/测试变更之后重新执行：
  `tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-final-closure-20261208.json`。
  结果为 exit 0，`expected_checks=64`、`results=64`、`missing_checks=[]`，62 项 pass、`watchdog-deploy` 为 pass-with-skips（仅隔离 HOME 的 2 项安装态检查跳过）、`keys` 为 report；`cleanup_complete=true` 且 `cleanup_errors=[]`。报告 revision 为 `789d033bf5848ce40fde5bdd73fe13b0728759a4`，产物目录为 `/private/tmp/ck-tests-l02s9fg6`。这证明当前源码门禁齐全，但不把 SKIP、keys inventory 或真实工具验收伪装成完成。
- 同一源码冻结下追加复核：`provider-supervisor-audit.py` 44/44、`tui-usage-audit.py` 11/11、`usage-audit.py` 19/19、`burn-runtime-audit.py` 20/20 均通过。它们仍是隔离夹具证据，分别不能替代真实 provider 回合、真实用户桌面视图或真实长时任务。
- 重新核对真实 provider 前置条件：本机 Codex CLI `login status` 为未登录；Claude 直连审查先返回 401 Invalid API key，去掉显式 API-key 环境后在 90 秒内无最终响应而中断；Pi/Google 一次最小请求返回 `fetch failed`；Gemini MCP 当前服务端口拒绝连接。未因此改动任何用户配置或再次启动长时 reviewer。
- G08 隔离交付叶仍保持原状：worker commit `75fbfbc062ba725945acc6804e70b1d223746ddd`、单测/gate 通过、candidate 只有 `greeting.py`；独立 reviewer 没有最终裁定，`receipt/journal/queue done` 仍不存在，项目 `loop.halt` 保留超时原因。未伪造 BUGS: 0，也未调用 accept。
- 因此 G02/G03/G07 获得当前版本的最新隔离证据但不改变其真实验收边界；G05 仍不操作被其他自动化占用的桌面；G06、G08 仍受真实 provider 可用性阻塞；G10 的源码 full 已冻结通过，但总目标仍未完成。


### 2026-12-08：Swift gate 回归修复与 v3 full

- 文档更新后的 v2 full（`/private/tmp/ck-final-closure-20261208-v2.json`）暴露 `swift-gate` 的健康探针等待残留计时进程问题：`test_healthy_capture_returns_without_waiting_for_timer` 用时约 3.33 秒，违反 2 秒上限；单独运行旧实现再次失败。未放宽超时断言。
- `tests/swift-gate.sh` 的 watchdog 改为保存每个 `sleep` 的确切 PID，在 TERM/INT handler 内终止并 `wait` 回收；不再通过关闭 job control 时的 `jobs -p` 发现计时进程。原有回归覆盖健康捕获快速返回、每次 timer 退出、损坏工具链有界退出和健康工具链拒绝坏代码。`bash -n`、`swift-gate-audit.py` 7/7、统一 harness 的 `--suite swift-gate` 7/7 通过。
- 修复后 full：`/private/tmp/ck-final-closure-20261208-v3.json`，UTC 2026-12-08 11:28:42 至 11:57:02（本地 Asia/Singapore 为 19:28:42 至 19:57:02）；exit 0，64/64 checks 齐全、62 pass、1 pass-with-skips、1 report，`missing_checks=[]`、`cleanup_complete=true`、`cleanup_errors=[]`。产物 `/private/tmp/ck-tests-5jcjl05g`。`watchdog-deploy` 仍有隔离 HOME 的 2 项 SKIP，`keys` 仍仅库存报告。
- v3 后以真实 HOME 补验 `python3 tests/watchdog-deploy-audit.py -q`：32/32 通过，退出 0。这补足当前安装副本的部署审计证据，但不改变 full 报告中隔离 HOME 的 2 项 SKIP，也不代表重启 launchd 或桌面 UI 已验收。
- 本条记录写于 v3 full 结束之后；文档事实更新单独跑 docs 门禁，不因追加验收事实无变化地重复 full。源码检查通过不改变 G01–G08 的真实工具、桌面和 provider 验收边界。


### 2026-12-08：续接复核与 Claude 独立审查再尝试

- 按续接入口重新核对 cwd、origin、HEAD 与工作区；目录仍为 `codingKeeper`，origin 为 `https://github.com/g8cc/codingkeeper.git`，HEAD `789d033`。继承工作区中的 54 个修改/未跟踪路径均保留；本轮未修改产品源码。`git diff --check` 通过。
- 当前源码隔离回归追加复跑：`session-safety-audit` 19/19、`session-hygiene-audit` 5/5、`session-binding-audit` 20/20、`usage-audit` 19/19、`tui-usage-audit` 11/11、`burn-runtime-audit` 20/20。它们只覆盖隔离夹具，不替代真实项目/工具行为。前一份源码 full `/private/tmp/ck-final-closure-20261208-v3.json` 仍为 64 项齐全、62 pass、1 pass-with-skips、1 report、cleanup 完成；本轮没有源码变化，未重复耗时 full。
- G08：本地 `claude auth status` 出现已认证提示，但这不证明 API 可用。移除显式 `ANTHROPIC_API_KEY` 后，对既有隔离候选运行一次真实 Claude Code 只读审查：plan 权限、仅 Read/Glob/Grep、严格禁用外部 MCP、safe mode、无会话持久化、0.5 USD 预算上限、75 秒上限。进程无 stdout/stderr，75 秒后仅向本次进程组发送 SIGTERM，退出 143；没有 final answer 或 `BUGS:` verdict。记录 `/private/tmp/ck-g08-real-delivery-claude-reauth-20261208.json`。随后 `ck-leaf.py verify` 仍 exit 0，候选 HEAD 仍为 `75fbfbc062ba725945acc6804e70b1d223746ddd`；没有调用 accept，queue 与 `loop.halt` 均未由本轮更改，人工暂停继续保留。隔离项目的 Git 未跟踪项 `runner.log` 在审查前已存在，不把它误报为 reviewer 改动。
- G05：只读查询 `cua-driver list_windows` 对 PID 6911 返回 `windows: []`；读取到当前前台为 iTerm2。没有启动、激活、抢焦点或点击 CodingKeeperBar；展开/收起、等待/暂停计数和 runner 退出刷新仍无用户视图证据。
- 认证状态的其他本地检查没有建立真实在线可用性：Codex login status 为未认证；Pi auth list 未得到可判定状态；OpenCode auth list 命令成功但没有可靠的认证字段。未发起其他真实模型请求，未改用户凭证。
- 本轮结论：没有新的源码缺陷证据或行为补丁；G01 的真实用户视图/dsh 投影、G02/G03 的真实 TUI 与 usage、G05 GUI、G06 在线故障恢复、G07 长时运行、G08 独立有效裁定和原子 accept 仍未闭环。整体目标继续进行中，不以离线回归全绿替代实装验收。

### 2026-12-09：隔离生命周期观察与崩溃登记缺陷

- 首次驱动 `/private/tmp/ck-g07-isolated-n7ysis9q` 的恢复阶段因临时 worker 夹具遗漏 `subprocess` import 失败；保留证据，未归因为产品。修正夹具后 `/private/tmp/ck-g07-isolated-lw62bejb/report.json` 记录 135 秒活动观察（27 点、心跳最大年龄 26.34 秒）、工作中暂停（约 2.47 秒）、runner SIGKILL 后 worker 自行退出、重启后两项任务各重试并验收，以及 180 秒 idle（36 点、RSS 2872–19072 KiB、项目文件 97→97、无陈旧 status）。两份报告均来自私有 HOME/项目、本地确定性 worker/reviewer，没有真实模型调用。
- 手工复查发现上述通过报告遗漏一份已死 owner 的 `.review-groups.*/<pgid>.json`；因此它不能作为结束清理全通过的证据。根因是 supervisor 在 owner 消失时对包括自身的进程组执行 SIGKILL，无法再依赖 runner EXIT trap 清理登记。
- `burn-runtime-audit.py` 先补充 runner 强杀后的空 registry 断言，并新增同目录不同 owner 的 live sibling 保护测试。旧实现两项均失败，日志 `/private/tmp/ck-g07-crash-registry-before-20261209.log`；`ck-review-process.py` 改为 owner 消失时仅移除自身精确登记、仅移除空父目录，清理失败仍通过 finally 杀死自有进程组。修复后两条通过，日志 `/private/tmp/ck-g07-crash-registry-after-20261209.log`。
- 当前源码相邻验收 `/private/tmp/ck-g07-crash-targeted-20261209.json`：burn-runtime 21/21、review-leaf 23/23、runner-boundaries 26/26，三项计划检查全通过、无遗漏、退出 0、cleanup 完成且无错误。带 crash/final registry 缺失、所有夹具 worker 已退出及稳定 idle 断言的观察重跑 `/private/tmp/ck-g07-isolated-anuxol9g` 正在执行；源码 full 仍待最终报告。

### 2026-12-09：桌面窗口发现纠正与后台交互边界

- 只读 CoreGraphics 全层枚举发现正式运行 PID 6911 的主面板 window 7580、layer 25、480×22，另有未显示的 layer 3 通知面板。`cua-driver list_windows` 的 layer 0 枚举漏掉状态栏 NSPanel，因此旧记录中的“没有可寻址窗口”不准确；精确传入 window_id 后可获得截图和 AXStaticText。
- 证据 `/private/tmp/ck-g05-gui-20261209-7nrvfrcp` 保存全层枚举、截图和交互前后快照。一次绑定精确窗口/capture_id 的后台中心点击返回 `effect=unverifiable`，新快照仍为 22px 高，未观察到展开；这不能单凭合成事件投递判断产品点击逻辑失效。操作前后前台均为 iTerm2，没有指针移动、前台激活或重启 App。
- 当前只证明面板和计数文本可读；继续核对实际计数来源。真实展开/收起、等待状态显示和 runner 退出后的用户视图刷新仍未验收，不以截图或离线 Swift 审计替代。

### 2026-12-09：修复后生命周期重跑与桌面计数对照

- `/private/tmp/ck-g07-isolated-anuxol9g/report.json` 为修复后完整重跑：135 秒活动观察 27 点、最大心跳年龄 31.29 秒、started_at 一致；工作中暂停约 1.21 秒、worker 消失、任务仍 ready、halt 保留；SIGKILL 后 worker 与该次 registry 均消失；重启后两项任务各尝试两次、有两个 journal/receipt。180 秒 idle 36 点全部 inactive/idle、无过期 status、RSS 2644–21484 KiB、首/末 3020/3416 KiB、项目文件 96→96。最终退出 0，owner/pid、active-leaf、review registry 均不存在，所有夹具 worker 已退出。只关闭本地 runner 生命周期/短时资源观察的这部分，不代替真实模型长时验收。
- `/private/tmp/ck-g05-counts-20261209-ntxk05su` 保存按桌面源码同一规则只读计算的 25 个登记项目与精确窗口截图/AX；前后输入稳定，计算结果 Codex running 1/attention 2、ZCode running 0/attention 15，与面板文本一致。未改真实项目任何状态；展开/收起、等待状态和退出刷新未因此验收。

### 2026-12-09：真实审查复现“禁止读取证据”并修复

- Codex 的当前自定义 provider 配置 `requires_openai_auth=false`；官方 login 状态不能证明该服务不可用。一次限定 45 秒、只对该进程关闭 MCP 的真实最小请求在 14.34 秒返回 READY，证据 `/private/tmp/ck-codex-configured-probe-20261209-bus2aszt/report.json`。未改用户配置、未另选模型。
- 使用只含现有 provider/model 的私有 CODEX_HOME 调用真实 `codexc-review-leaf --lane codex`，在 25.4 秒取得明确裁定：文件读取机制需要执行命令，而提示禁止全部命令，因此无法核实 manifests/diff/blobs/gate，BUGS: 1。证据 `/private/tmp/ck-g08-configured-review-20261209-a76pqn71/report.json`。该 nonzero-bug verdict 未被接受，原队列/halt 均保留；私有凭证配置已删除，用户配置未改。
- 根因在共享提示拼装与实际工具能力不匹配。新增 review-leaf 回归，Codex/auto 两分支在旧实现均失败（`/private/tmp/ck-g08-review-read-permission-before-20261209.log`）；修复按已解析车道拼装提示，仅 Codex 允许读取明确证据的本地只读命令，仍禁项目代码/测试/gate/构建/网络/修改/委托。ZCode 的原生读取和全部命令禁用保持原合同。修复后该回归及 ZCode 邻接测试 2/2 通过，日志 `/private/tmp/ck-g08-review-read-permission-after-20261209.log`。
- 先前进行中的 full `/private/tmp/ck-g07-registry-full-20261209.json` 已主动取消，status cancelled、exit 130、cleanup_complete=true、cleanup_errors=[]，不冒充通过。当前新增审查修复的两轮真实审查与四套定向测试正在执行，结束后重新冻结源码并跑 full。

### 2026-12-09：实际交付、账本与周期巡检证据补齐

- G08 实际候选 `75fbfbc062ba725945acc6804e70b1d223746ddd` 的 gate 重验通过。完整证据仅 5877 字节，包含 baseline/candidate manifests、diff、8 个 UTF-8 blobs 及真实 gate 输出；在两个新建真实 Codex 上下文中完整内联，25.84 秒和 16.57 秒取得有效 `BUGS: 0`。未伪造 verdict，也未让审查者重跑 gate。证据 `/private/tmp/ck-g08-inline-verdict-20261209-jvyypmga/report.json`，完整 packet 摘要 `c96f1306c9302f79185a7ad7e96db2f6789e47e886b36d9beccaa110004a0bfd`。
- 自有项目只用 `resume-if-match` 撤销原超时 halt，再通过正常 `accept`：receipt/候选指纹、队列勾选及 journal 相符，pending/active-leaf/halt 均不存在，`ck status` 退出 0。用户配置未变，私有凭证文件已删。此证据关闭 G08 的实际交付出口；内置文件工具读取在修复提示后仍遇到 120/180/150 秒有界超时，保留未验证边界，不重复盲试。
- G03 `/private/tmp/ck-g03-real-codex-receipts-20261209-wp3z_zmr/report.json` 核对两轮真实 token：13920/155 与 14681/177，均与 review 账本、leaf、tool、phase 一致；费用无回执保持 null/unknown。`/private/tmp/ck-g03-real-budget-20261209-pv6j1j68/report.json` 用实际 8 次请求账本确认 max_requests=8 时 begin 被拒绝，账本不变、无 pending、无第 9 次模型请求，临时自有预算已恢复。
- 正式 watchdog 只读观察已完成：`/private/tmp/ck-watchdog-observe-20261209-pscghkhk/report.json` 在 400.52 秒内观察到两次新心跳，间隔 305 秒，对应每轮工作后 sleep 300。alive guard 的 600 秒调度及大于 900 秒陈旧告警是另一层；本轮未重载服务。

### 2026-12-09：Codex 原生 socket 链接兼容与重新冻结

- 当前真实 Codex 0.174.0 把所选 Unix 入口发布为指向实际 socket 的符号链接，旧 `lstat` socket 检查拒绝它而退回旧发现路径。新增真实监听/转发回归先失败（`/private/tmp/ck-native-endpoint-symlink-before-20261209.log`），严格解析所选绝对入口并固定 socket 后通过；普通文件/断链继续拒绝，关闭时外部链接与 socket 都保留。
- `/private/tmp/ck-native-endpoint-targeted-20261209.json` 为终态 passed、exit 0、零 SKIP、cleanup_complete=true、cleanup_errors=[]：session-binding 22、codex-rpc 18、provider-supervisor 44、pane-rollout 5 共 89 项通过。真实本地 relay `/private/tmp/ck-native-relay-diagnostic-20261209-_48e65tt/report.json` 在 0.67 秒启动、退出无残留，未发模型请求。
- 第二次 full `/private/tmp/ck-closure-full-20261209-v2.json` 因此主动取消，status cancelled、exit 130、cleanup 完成且无错误；不把已完成检查代替完整通过。实装目录的 `ck-review-process.py` 和 `ck-session.py` 待当前源码 full 通过后备份并原子同步。
- 双窗真实验收初次已有准确 bound ID，但转录文件在首次输入前尚未创建；临时验收脚本据此提前退出，未认定为产品缺陷。只调整私有验收脚本允许延迟创建转录，继续实际回合和精确恢复检查。

### 2026-12-09：v3 完整门禁、SKIP 补证与两项实装同步

- `/private/tmp/ck-closure-full-20261209-v3.json` 终态 passed_with_skips，2026-12-09 05:34:26Z–06:08:01Z，64/64 完整、61 pass、2 pass_with_skips、1 report、exit 0、missing_checks=[]、cleanup_complete=true、cleanup_errors=[]。包含进程登记清理、审查读取许可与原生入口符号链接修复；不覆盖下文后续新增的 resume 权限修复。
- full 中 syntax 的 trivial Swift 探针 90 秒超时；空闲时使用 SWIFT_GATE_PROBE_TIMEOUT=180 补跑 syntax，`/private/tmp/ck-closure-swift-supplement-20261209.json` 为 passed、无 SKIP、exit 0、cleanup 完成。原 full 的 SKIP 记录保留。
- v3 全部 210 个冻结文件核对一致后，备份并原子同步正式 `~/.codingkeeper/bin/ck-review-process.py` 与 `ck-session.py`，证据 `/private/tmp/ck-helper-deploy-stage-20261209-f_2pkcub/report.json`；未重载 launchd，未重建运行中的桌面。真实 HOME `/private/tmp/ck-closure-real-home-watchdog-deploy-20261209.log` 32/32 通过，无 SKIP。`/private/tmp/ck-closure-install-final-20261209-4nlixm8j/report.json` 26 个唯一 helper 全部匹配，三项 LaunchAgent 均加载。后续源修复还需再次同步 ck-session。

### 2026-12-09：真实双窗/恢复闭环与权限兼容修复

- `/private/tmp/ck-real-codex-two-pane-20261209-ambhnuq_/report.json` 两个真实 TUI 在同 cwd 分别取得独立 marker 响应、不同 ID/source 和准确 selector；后续手动 resume 显式带 `--sandbox read-only`，上游返回“Permission overrides are not supported when resuming a remote task”。该失败未计完成；私有 tmux/进程已清理，凭证配置删除，用户配置未改。
- 初次隔离复制转录时，SQLite 仍保存原绝对路径，原生恢复实际可见但 Keeper 正确拒绝越界源；只恢复原自有 CODEX_HOME 后，`/private/tmp/ck-real-codex-two-pane-20261209-z4asccar/report.json` 两个原 ID 各自回忆正确历史 marker，135 秒 29 点 selector 稳定，正常退出且 cleanup_complete=true。此路线未加显式 resume 权限参数，不把它当作权限问题已修。
- 初版实验曾在 provider 命令构造层删除参数；证据不充分时已全部回退，保留 `/private/tmp/ck-resume-permission-experiment-20261209-_60bslod`。最终修复放在所有原生手动/自动恢复共用的 relay 参数改写处：新建保留显式权限，远程 resume 沿用原 thread 权限，不重放被上游拒绝的 sandbox/approval 选项；保留 model/provider、目录、ID 和 `--` 后原文。
- `/private/tmp/ck-relay-resume-permissions-before-20261209.log` 旧 relay 13 个分支失败；修复后 `/private/tmp/ck-relay-resume-permissions-after-20261209.log` session-binding 24/24 通过，覆盖分离/内联/短权限参数及自动模式、新建权限不丢、选项值和提示分隔符。修复后显式 read-only 的真实两条历史恢复正在验证，随后冻结 v4 full。
- 其他真实 provider 前置调用 `/private/tmp/ck-real-claude-pi-20261209-hqbnp5oc/report.json`：Claude 65 秒无输出有界退出；Pi 原生 assistant 为 Request timed out，未有有效响应，CLI exit 0 不能作为成功。私有脚本曾把 user echo 当响应，核对原生 role 后明确不采纳。用户配置哈希一致，临时凭证已删除；G02/G06 的其他工具不因此验收。

### 2026-12-09：Codex provider backend 热刷新闭环

- 根因复现：真实 Codex 401 后更新有效 provider 配置，旧 app-server 仍把请求发送到原 loopback 端点；只重启 TUI/复写旧 relay 不会刷新 app-server 的缓存。旧证据 `/private/tmp/ck-real-codex-two-pane-20261209-ob09au0w/report.json` 的 `real_recovery_response=false` 保留为失败基线。
- 隔离旧红：`/private/tmp/ck-provider-native-refresh-before-20261209.log` 的 transport 回归因缺少 `CodexTransport.restart` 两项报错；新增 supervisor 回归 `/private/tmp/ck-provider-native-refresh-supervisor-before-20261209.log` 证明恢复 TUI 仍连接 old backend 且失败替换不能安全收敛。
- 修复 `ck-session.py`：新增只管理自有 backend 的 `CodexTransport.restart`；先验证命令和外部 endpoint 边界，再关闭旧 relay，分配新 attempt 并启动私有 relay/app-server。修复 `ck-tool-supervisor.py`：准备阶段只校验 resume 命令，所有用户/配置 guards 通过后才刷新 backend；刷新失败不启动陈旧 resume。旧 attempt 不能关闭新 attempt。
- 新绿：`/private/tmp/ck-provider-native-refresh-session-after-20261209.log` session-binding 26/26；`/private/tmp/ck-provider-native-refresh-repo-supervisor-full2-20261209.log` provider-supervisor 46/46；`git diff --check` 通过。真实验收 `/private/tmp/ck-real-codex-two-pane-20261209-kiji4756/report.json` 的 provider wait、configuration change consumed、real recovery response、same thread/selector、private credential removal、user config unchanged 和 cleanup 全部为通过。
- v4 full `/private/tmp/ck-closure-full-20261209-v4.json` 在本修复前已终态 64/64、无失败，作为源冻结前基线；本修复应用后必须重新冻结并跑 full，不能用该基线替代最终门禁。随后还需按发布流程同步已安装 `ck-session.py` 与 `ck-tool-supervisor.py`，再跑真实 HOME 部署审计和 helper inventory；Claude/Pi/OpenCode、桌面 UI、长时真实模型和发布签名边界仍不因 Codex 证据自动关闭。


### 2026-12-09：OpenCode 真实双窗、恢复、用量与 full 实装

- `/private/tmp/ck-real-opencode-dual-pane-20261209-o956ij92/report.json`：真实 OpenCode 2.0.32、同 cwd 两个不同 session，各自返回独立 marker，关闭后按原 ID 恢复均正确回忆历史；actual native assistant 和完成事件核对通过，用户配置未改、私有凭证删除、无自有进程残留。G02 的 OpenCode 真实路径补足，Claude/Pi 仍保留。
- `/private/tmp/ck-real-opencode-provider-recovery-20261209-sfn2zuv9/report.json`：真实 HTTP401 后进入 provider wait，原配置恢复后指纹变更被消费，同一 session 自动 `continue` 并返回正确历史 marker。全套 cleanup 通过，用户配置未改。G06 的 OpenCode 路径补足。
- `/private/tmp/ck-real-opencode-native-usage-20261209-o52qkbdp/report.json`：两个实际回合 input/output 为 808/13 和 74/13，各 request_count=1，与 Keeper native helper 账本完全一致。原生 cost=0 仅按回执保存，不代表外部账单价格经过验证；此 helper 包裹实际回合的验收不替代生产 loop 自动记账接线。
- `/private/tmp/ck-closure-full-20261209-provider-refresh-final.json`：2026-12-09 11:04:40Z–11:40:22Z，64/64 齐全、exit 0、零失败/遗漏、cleanup 完成；唯一 SKIP 是隔离 HOME 两项 watchdog-deploy 安装检查。210 个冻结文件全匹配后原子同步 `ck-session.py` 和 `ck-tool-supervisor.py`；备份/部署 `/private/tmp/ck-provider-refresh-deploy-20261209-lwq8fn5c/report.json`。真实 HOME 补验 `/private/tmp/ck-provider-refresh-real-home-deploy-20261209.log` 32/32，无 SKIP；安装清单 `/private/tmp/ck-provider-refresh-install-inventory-20261209-agnbw81b/report.json` 26 helpers 全匹配、三 LaunchAgent 加载，未重载服务。

### 2026-12-09：真实 Pi 超时与 supervisor 无限 waitpid

- 一次有针对性的私有 Pi SSE/65 秒超时/禁用原生重试/低推理验收 `/private/tmp/ck-real-pi-dual-pane-20261209-xrp1lpgf/report.json` 仍产生 native assistant `Request timed out.`，不把 user echo、exit 0 或 composer 当作在线成功。用户配置未改，私有凭证已删除。
- 退出后只剩本次已登记 supervisor 43913 和子进程 43934，后者 Darwin 状态 `?Es`；精确进程采样 `/private/tmp/ck-real-pi-supervisor-wait-sample-20261209.txt` 证明 supervisor 阻塞在 `os_waitpid/__wait4`。TERM 后仍不结束，只对精确自有 supervisor KILL，随后两者均 absent；未杀用户进程或其他组。
- 新增回归 `/private/tmp/ck-supervisor-bounded-stop-before-20261209.log` 两项旧红：stop 使用阻塞 waitpid，stop 抛错会跳过 provider event/control 清理。修复为 TERM/KILL 后最多 3 秒 WNOHANG 回收，并通过 finally 保证 PTY、终端、信号和本代状态清理；`/private/tmp/ck-supervisor-bounded-stop-after-20261209.log` 两项新回归及 replacement 失败/正常退出相邻分支 4/4 通过。新源码再次 full 和安装同步尚待执行，之前 full 不覆盖本补丁。
- 桌面最新精确后台观察 `/private/tmp/ck-g05-exact-before-20261209.json` 为 off_space_or_ax_unresolved，截图不可用；没有发点击、激活或全局输入。用户前台 KeyDrop 保持不变；G05 真实交互仍未验收。

### 2026-12-09 续接：Codex 首回合原生 usage binding 竞态
- 完整门禁后的真实 HOME 补证：`python3 tests/watchdog-deploy-audit.py` 直接针对当前 HOME 执行 32/32、无 SKIP，包含已安装运行副本与 plist 核对；只读 `launchctl list` 观察到 watchdog loaded，未执行 reload/bootstrap/kickstart。仅此补齐 G10 的真实 HOME 安装探针，不表示该常驻服务已加载或执行本轮 Codex loop 代码。
- 当前工作树冻结清单：`/private/tmp/ck-closure-source-freeze-20261209-codex-first-usage-readiness.json`，210 个普通文件含继承改动、untracked 源码/测试/计划逐项带 SHA-256 与 mode；源冻结完成后仅会再改该计划文档以记录本证据，随后重新核 hash。

- 复核真实 production-loop 现场 `/private/tmp/ck-real-codex-production-loop-20261209-1aqyx6ln/report.json`：自动 loop 已成功执行 worker 与 repair，但 worker ledger 的 `native.available=false`、token unknown；同一原生 Codex JSONL 在首个 `token_count` 前生成，session binding 文件随后才完整绑定 thread/source。repair 行有精确 source 和 cursor，native cumulative delta 为 12390/51，与账本一致。原验收脚本因未捕获首回合来源报 `not_closed`，不改写为通过。
- 旧红回归 `/private/tmp/ck-tests-xz2l5l0c/audit-tui-usage.log`：两项失败，分别复现首 feed 在 session source 出现前预留/投递，以及 binding 永不出现仍错误成功投递。修复后受管 Codex loop 默认等待当前 generation 的精确 pane/thread/session-file binding，最多 30 秒（`CODEXC_NATIVE_READY_TIMEOUT`，0–300）；超时不建 reservation、不发送请求。legacy/unmanaged pane 与显式调试 rollout 不改变。参数通过 `codexc` 的 tmux 环境传递；`docs/TOOLS.md` 已记载。
- 新绿 `/private/tmp/ck-tests-oqinsvnn/report.json`：`tui-usage` 13/13；相邻 `startup` 23/23、`loop-daily` 42/42、`codex-watch` 14/14 与 docs 套件均通过。
- 修复后 full `/private/tmp/ck-closure-full-20261209-codex-first-usage-readiness.json`：2026-12-09 15:20:17–15:48:30 UTC，64/64 预计检查齐全、exit 0、cleanup 完整；唯一 SKIP 仍是隔离 HOME watchdog-deploy 的两项安装态检查。真实 HOME 上 `~/.codex/bin/codexc` 和 `codexc-loop` 是指向源码的符号链接，磁盘入口自然指向当前文件；本轮没有重启或改变既有 supervisor/launchd。该部署事实不替代下一次真实自动 loop 首回合复验。
- G03 仍部分完成：真实 Codex production-loop 首回合未知计量缺口有根因及代码修复，但尚未用修复后真实模型回合完成自动账本对照；Pi production loop 与费用外部账单仍未验收。人工 halt 与已有真实项目状态未改。

### 2026-12-09 续接：bounded-stop 最终门禁、实装与真实工具证据

- bounded-stop 修复后的 full `/private/tmp/ck-closure-full-20261209-bounded-stop-final.json`：2026-12-09 11:51:25–12:21:01 UTC，64/64 预计检查齐全、exit 0、无失败、cleanup 完整；状态为 `passed_with_skips`。唯一 skip 是隔离 HOME 下 watchdog-deploy 的两项真实安装态检查；`keys` 是库存报告，不是失败或服务健康结论。
- 源冻结 `/private/tmp/ck-closure-source-freeze-20261209-bounded-stop-final.json`：210 个文件当前逐项 SHA-256 全匹配，无缺失或漂移。原子部署报告 `/private/tmp/ck-bounded-stop-deploy-20261209-ya3javsm/report.json` 显示 `ck-tool-supervisor.py` 已部署且未重载 launchd；真实 HOME 只读 inventory `/private/tmp/ck-bounded-stop-install-inventory-20261209-8_tgz42s/report.json` 为 26/26 runtime 文件匹配、3/3 LaunchAgent loaded。加载状态不证明新代码已由现存服务进程加载。
- G03：真实 OpenCode production loop `/private/tmp/ck-real-opencode-production-loop-20261209-sz8_jvj1/report.json` 的 worker native usage（496/9 tokens、1 request）和 repair（184/21 tokens、1 request）与同一 leaf 的自动账本一致；无 pending reservation，人工 halt 保留，没有 review/accept。native 回执 cost=0 不等于外部账单已验证。此项不外推至 Codex/Pi 生产 loop 或其他工具。
- G02：Pi 通过基于已验证 OpenCode-compatible endpoint 的私有配置完成同 cwd 双窗及两个原 session ID 恢复，证据 `/private/tmp/ck-real-pi-opencode-provider-dual-pane-20261209-rjhlrrh7/report.json`；默认 Pi hub provider 仍有真实 timeout，不能据此标记默认 provider 通过。G06 的真实 dsh provider recovery、G01 的 dsh projection/workspace 成员及同一用户视图清理仍未验收；先前一次 dsh preflight 仅证明返回了协议事件，不构成这些闭环。
- 以上证据没有关闭 G05 GUI 交互、Claude 完整回合、Pi 默认 provider、Codex/Pi production usage、真实模型长时运行、dsh session/provider/清理验收或正式签名发布。保留原用户状态和人工 halt；后续按各项独立验收，不以本次 full 或已加载服务状态代替。


### 2026-12-10：dsh 真实恢复补证与未发货实验撤回

- `/private/tmp/ck-real-dsh-provider-recovery-20261210-verified.json`：隔离 HOME/项目运行生产 headless turn 与真实 dsh；先使用私有 loopback 故障端点，观察 `waiting_provider` 及已保存 session，再原子恢复复制的有效配置。恰好两次 JSON/stdin 调用，首次新建、恢复精确沿用原 ID，实际 final marker、退出 0、用户配置哈希一致、私有凭证删除及 cleanup 全部通过。原临时 verifier 将首次新建错误地要求为 resume 的失败报告保留，不作为产品缺陷或验收通过。
- G01 的 dsh 缺口是投影/成员关系及同一用户视图资格验证，不是缺少一个任意新删除 API。上一轮新写的 cleanup helper/测试缺乏已复现的既有行为缺陷，且未充分处理共享存储并发写者；全部未发货代码已撤回到私有审查归档 `/private/tmp/ck-dsh-cleanup-unshipped-review-20261210-pt_rdj0s`。相关 full 被取消（exit 130、cleanup 完整），不计为通过门禁。
- 一次撤回前的临时 helper 调试调用遗漏隔离环境，实际重序列化了真实 dsh 的三份 JSON 存储。使用的不存在测试 ID 未命中；随后只读核对 JSON 可解析、workspace/projection/schedule 表计数分别为 7/7/40，与预查一致。没有字节级事前备份，不能据此声称原字节未变或排除并发更新损失。影响记录 `/private/tmp/ck-dsh-real-store-debug-impact-20261210.json`；没有继续写真实存储尝试“恢复格式”。

### 2026-12-10：首轮 readiness 真实复验发现惰性日志等待冲突

- 当前提交 `7b524d0` 的真实私有复验 `/private/tmp/ck-real-codex-production-loop-20261210-9yhsnfql/report.json` 为 `not_closed`：原生 binding 已含精确 thread ID 与日志路径，但日志文件尚未创建，runner 每 30 秒重复等待，首条请求从未发送；cleanup、私有凭证删除、用户配置哈希及 runner 锁回收通过。保留该失败证据。
- 最小回归直接使用真实 Binding、Bash runner 与私有 tmux shim，让 `feed_msg` 才创建日志；旧实现在发送前失败。旧红日志 `/private/tmp/ck-codex-first-feed-before-20261210.log`。修复增加原生 `thread/start` 来源标记与仅供 admission 使用的 `select-feed`；正常 watcher/完成读取继续校验落盘元数据。首轮预留在用量锁内防重复，日志创建后核对 ID/项目/主会话后才采纳原生累计 token。
- 定向新绿：`tui-usage` 20/20、`session-binding` 28/28、`codex-rpc` 19/19、`usage` 19/19；日志 `/private/tmp/ck-codex-first-feed-*-after*-20261210.log`。真实重跑已投递首条请求并创建正确日志，但当次供应商显示网络重连、100 秒内没有完成回执，runner 正常超时并记录 unknown；不能将其记为真实用量对照通过。最终 full 与实装核对待当前源码冻结后执行。


### 2026-12-10：Pi 同类首轮缺口修复与真实记账对照

- `/private/tmp/ck-real-pi-production-loop-20261210-ie6z7a6s/report.json` 复现真实 Pi 首轮回执 514/55 token，而账本原生来源为空、两项 token 均为 null。先红回归 `/private/tmp/ck-pi-first-usage-before-20261210.log` 复现该漏计；修复以当前 live supervisor 自动分配的新 ID 预留首次请求，日志落盘后核对原生项目目录、ID 和 cwd。共享身份校验由 `ck-watcher.py` 复用；显式/恢复 ID 缺少日志仍保留 unknown。
- 第一次新实现真实复验 `/private/tmp/ck-real-pi-production-loop-auto-20261210-tnrq6ob1/report.json` 没有完成两轮：临时 verifier 将输出限制为 256，原生回执显示全部输出预算被 reasoning 用尽（`stopReason=length`），没有最终响应。runner 正确停炉，原生 512/258 token 与首轮账本一致；该失败保留，不归因为产品、不当成功。
- 将仅私有 verifier 的输出上限改为 2048 后，`/private/tmp/ck-real-pi-production-loop-auto-2048-20261210-rgy148q4/report.json` 完整通过：生产 loop 的 worker 128/134、repair 197/610 token 各 1 request，独立解析原生文件所得数据与自动账本逐项相同，叶子 ID 一致；真实 DONE/BLOCKED marker 均核对，队列未验收、没有 review/journal、halt 保留、无 pending、runner 锁和自有进程全部回收。用户 Pi/OpenCode 配置哈希不变，私有凭证删除。provider 报 cost=0，不代表外部账单已核对；默认 Pi hub provider 仍未验收。
- 当前 `tui-usage` 25/25 全过，覆盖 Codex 与 Pi 首轮、同目录错误会话/项目、目录越界、过期 supervisor、并发/重试与预算拒绝；`session-binding` 28/28、`codex-rpc` 19/19、`usage` 19/19 的相关通过记录保留。变更后统一 full 由既有 `.githooks/pre-commit` 执行，提交必须等待其成功，完整日志 `/private/tmp/ck-first-native-usage-commit-20261210.log`；不绕过钩子。镜像报告 `/private/tmp/ck-first-native-usage-precommit-20261210.json` 用于保留该次执行的完整清单与 SKIP，清理终态与提交退出码另由旁置验收记录 `/private/tmp/ck-first-native-usage-acceptance-20261210.json` 核对；该记录必须由实际执行生成，预留路径本身不表示门禁通过。
- Codex 新实现的真实 `/private/tmp/ck-real-codex-production-loop-20261210-pjr2fcp8/report.json` 证明首条请求可发送、日志随后创建，但当前默认端点 TCP 连接被拒、TUI 持续 network reconnect，未取得完成回执；100 秒超时与 unknown 记账、cleanup 均保持。该外部阻塞与离线回归结果分别保留，不重复盲试。
- 本轮涉及的五个 CLI/runtime 入口均为 `~/.codex/bin` 指向当前源码的符号链接；后台自包含副本在 full 门禁后按 hash 核对并原子同步，只改已确认的 helper（新增 Pi 路径修复后共五个），不重载 launchd 或已有 runner。实装与门禁终态见旁置验收记录；桌面交互、Claude 完整回合、其余 provider 恢复和真实模型长时运行仍保留原缺口。


### 2026-12-10：最终审计补齐 Pi 原生目录与旧 Codex 兼容分支

- 首次 pre-commit full 因发现新的真实恢复缺陷而主动取消，未生成提交。原报告 `/private/tmp/ck-first-native-usage-precommit-20261210.json` 记录 `cancelled`、8/64 检查、exit 130、cleanup 完整、无清理错误；Git hook 返回 1，HEAD 仍为 `7b524d0`。该次 syntax 的 Swift 探针超时如实保留 SKIP，不当作通过证据。
- 真实 Pi `/private/tmp/ck-real-pi-provider-recovery-20261210-qisy021u/report.json` 收到一次本地 401 后未进入 waiting_provider；根因是恢复事件只接受旧单尾横线目录，已安装 Pi 原生目录是 `--<encoded-cwd>--`。新增两项回归在旧实现均失败（`/private/tmp/ck-pi-native-recovery-before-20261210.log`），修复后新旧布局、错误项目、相邻目录和链接越界检查通过（`/private/tmp/ck-pi-native-recovery-after-20261210.log`）。未修改或伪造原生会话元数据。
- 新实现真实 `/private/tmp/ck-real-pi-provider-recovery-20261210-zix0yjcb/report.json` 已进入 waiting_provider、检测到配置变化并尝试恢复，但原生 Node 在 TERM/KILL 后停留内核 `?Es`，未能在既定有界等待中回收。诊断 `/private/tmp/ck-real-pi-provider-recovery-20261210-lezhnrrz/supervisor-exception.json.stop` 记录 `TimeoutExpired` 及后续 `PermissionError`；只在私有验证器给额外两秒宽限仍复现（`9oifq63h`），未据此延长产品超时或标记 G06 通过。所有五次私有验证都完成自有进程清理、删除私有凭证，用户配置哈希保持一致。
- `provider-supervisor` 50 项初跑仅旧 Codex 无 native relay 的投递场景失败（`/private/tmp/ck-pi-native-recovery-supervisor-final-20261210.log`）：没有 binding 文件时 selector 已回退 legacy，新 admission 却仍强制 binding。新增最小回归先红 `/private/tmp/ck-codex-legacy-admission-before-20261210.log`；投递现在仅在 binding 存在时启用 native 校验，与 selector 一致，未放宽已有受管绑定。修复后 `tui-usage` 26/26（`/private/tmp/ck-first-native-usage-tui-final2-20261210.log`），原失败的真实 runner/假 CLI 恢复场景单项通过（`/private/tmp/ck-codex-legacy-admission-supervisor-after-20261210.log`）。整个最终快照仍须统一 full。
- 最终提交由既有 pre-commit full 执行，计划证据：`/private/tmp/ck-first-native-usage-final-commit-20261210.log`、`/private/tmp/ck-first-native-usage-final-precommit-20261210.json`、`/private/tmp/ck-first-native-usage-final-acceptance-20261210.json`。只有实际终态为成功且测试树与提交树一致才完成本轮源码门禁。后台五个 Python helper 的备份、原子同步与真实 HOME 部署审计在该旁置记录补充，预留路径不表示已执行。


### 2026-12-10：Pi 真实退出根因修复与最终快照验收

- 第二次 pre-commit full 同样主动取消，未生成提交。报告 `/private/tmp/ck-first-native-usage-final-precommit-20261210.json` 记录 `cancelled`、23/64 检查、exit 130、cleanup 完整、无清理错误；已执行项均通过，Swift 完整 typecheck 通过。该历史终态不代表当前修复后的完整门禁。
- 退出失败的根因是 supervisor 在 `stop` 内暂停了主事件循环，原生 Node 的最后终端输出填满自有 PTY，进程被卡在内核退出阶段；仅增加等待无效。私有 drain-only 诊断 `/private/tmp/ck-real-pi-provider-recovery-20261210-0435yyi6/report.json` 定位了根因，诊断补丁不作产品验收。产品现在仅在既有 TERM 宽限和有界回收期间读取自己的 PTY，未增加超时，仍最终 KILL 自有进程组及后代。
- 两项 256 KB 退出输出回归在旧实现均失败（`/private/tmp/ck-provider-pty-drain-before-20261210.log`）；最终替换、关停、有界回收及清理失败分支 4/4 通过（`/private/tmp/ck-provider-pty-drain-after3-20261210.log`）。`provider-supervisor` 52/52 记录 `/private/tmp/ck-provider-native-exit-supervisor-final-20261210.log` 保留作迭代证据；运行中有最后调整，故最终完整覆盖仍以冻结快照的 full 为准。
- 最终产品代码的真实 Pi 验收 `/private/tmp/ck-real-pi-provider-recovery-20261210-yb0br18a/report.json` 为 pass：真实 TUI 收到一次私有 loopback 401，watcher 自然发布 waiting_provider，原子更新私有有效配置后 supervisor 自动沿原 ID `ffcce27f-1a94-4b92-9fde-add2136546cb` 恢复，真实 assistant 返回私有 marker 且原生 stopReason 为 stop。无手工事件、无手动 resume，只有一个原生会话，配置指纹改变；自有进程、supervisor 状态、私有凭证均清理，用户配置哈希不变。此项补齐 G06 的 Pi 私有 OpenCode-compatible 配置路径，不代表默认 Pi hub、外部账单或其余工具验收。
- 冻结后的提交继续由原有 `.githooks/pre-commit` 执行 full，不绕过钩子。新证据路径 `/private/tmp/ck-first-native-usage-verified-commit-20261210.log`、`/private/tmp/ck-first-native-usage-verified-precommit-20261210.json`、`/private/tmp/ck-first-native-usage-verified-acceptance-20261210.json`；只有检查齐全、提交成功、测试源码与提交树一致才完成本轮门禁。此前两个已取消的同类路径保持历史记录。
- full 成功后按既有授权备份并原子同步五个漂移的 Python helper，再核对全部 26 个后台 helper、三个 plist/loaded 参数并执行真实 HOME 的 watchdog-deploy 审计；结果写入上述旁置验收记录。CLI 五个入口为源码软链；不重载 launchd、不重启现有 runner，磁盘同步也不声称长驻进程已重载。G01/G02/G03/G05/G06/G07 的其余真实工具和用户视图缺口继续保留。


### 2026-12-10：KeyDrop 真实 provider 收敛与 Claude 外部阻塞

- 本轮仅在隔离 HOME、临时项目和临时 tmux socket 中使用 KeyDrop 条目；没有写入用户生产配置、队列、halt 或真实会话。保留证据只记录条目 ID、模型、脱敏结果和清理状态，不记录凭据。
- Codex 条目 `3bde4fc7-7de8-4a88-bac5-4ac9780232b5` 的真实 production loop 已通过：worker/repair 两次实际请求分别为 10774/8、10848/20 input/output tokens，自动 usage ledger 逐项匹配，同一 leaf `f0fa4df60d774116b037186571c95f2d`，DONE/BLOCKED marker、pending reservation、runner lock 和自有进程清理均通过。证据：`/private/tmp/ck-keydrop-codex-production-loop-20261210-9i63byqm/report.json`。
- ZCode 条目 `f535a5a4-cd02-4262-a026-6e26272788f9` 的真实自动恢复已通过：loopback 401 后自然进入 `waiting_provider`，配置变更后沿原 session `sess_6c5602d4-fc3f-4435-b416-b135e88dba63` 自动恢复，真实 assistant marker、单一 native session、cwd 归属和清理均通过。证据：`/private/tmp/ck-keydrop-zcode-recovery-20261210-24n13of6/report.json`。
- Claude 条目的隔离实验能启动 Claude Code TUI，并在私有 loopback 401 后进入 `waiting_provider`，但恢复未取得可核对的 assistant 完成回执。两份恢复报告记录 `not_closed` 且 `native_errors_after_restore` 为空，不能据此认定恢复请求返回 503；另一份独立 TUI 终端记录同时出现模型未识别提示及 `503 all hosts are at capacity`，但该证据不能归因到自动恢复请求，也不能证明候选模型可用。实验均在隔离清理、凭据删除和用户配置哈希核对后结束，不能把 401 等待阶段误报为完整 Claude recovery。证据：`/private/tmp/ck-claude-keydrop-recovery-20261210-erlysl7p/report.json`、`/private/tmp/ck-claude-keydrop-recovery-20261210-60h24k95/report.json`、`/private/tmp/ck-real-claude-keydrop-tui-20261210-zr27xbcd/terminal.raw`。
- 当前真正阻塞总目标的不是离线源码门禁：G01 仍缺 dsh 投影/成员关系及同一用户视图删除验收；G05 仍缺前台展开/收起、等待/暂停显示和退出刷新验收；G07 仍缺真实模型长时资源曲线；G04 仍缺正式签名/公开发布决策。G02/G03/G06 的 Claude 与默认 Pi hub 也保留外部 provider 可用性边界。没有前台激活授权、明确 disposable dsh ID、签名发布范围或稳定有效 Claude/Pi provider 时，不能安全伪造这些出口。


### 2026-12-11：证据更正提交与剩余出口复核

- 独立文档复审发现，Claude 恢复报告只证明 `not_closed`、没有 assistant 完成，不能将另一份 TUI 记录中的模型未识别/503 归因到自动恢复请求。已修正计划与变更记录；docs 审计 5/5 通过，提交 `dd74d2c`（`docs: clarify provider recovery evidence`）。提交前 pre-commit 完整门禁通过；唯一安装态覆盖边界为隔离 HOME `watchdog-deploy` 的 2 个 SKIP，`keys` 仍是库存 report。未 push。
- 经用户授权使用 KeyDrop 后，2026-12-11 对一个隔离 Claude 候选执行一次性真实请求探针：55 秒超时，exit 143，无原生事件、assistant marker 或 session ID；不能作为 provider 成功或恢复闭环证据。隔离配置清除、用户配置哈希未变、临时目录清理均通过。脱敏结果：`/private/tmp/ck-claude-keydrop-probe-20261211.json`。未继续重试。
- G05 只读复核：已安装菜单栏进程仍在运行，但后台 launch 返回 `window_ready=false`、无窗口；`list_windows` 仍为空，桌面捕获失败。没有前台激活、点击或打断其他桌面任务，因此用户视图没有新通过证据。
- G01 未添加 dsh 删除产品能力：现有审查过的未发布草案已明确撤回，原因是没有复现既有错误路径，且跨多个 dsh JSON store 与投影目录存在 live-writer 并发一致性风险。已知隔离 dsh headless 回合只留下 session projection record，并没有 `workspace.json`/实际 workspace 成员关系可用于验证全链删除；未指定任何真实 disposable ID，也未改用户存储。需要有可删除目标与 dsh 写入静止条件后，才可从同一 UI 做端到端验收。
- 今日新增无产品源码改动。G02/G03/G06 的 Claude 与默认 Pi provider 回合仍未通过；G04 的正式签名/公开发布需明确发布目标与签名身份；G07 真实模型长时资源曲线未取证。G01、G05、G07、G04 仍是总目标未闭环的主要出口；full 全绿不能替代这些实机/外部条件。


### 2026-12-11：按用户本地范围自建真实会话、操作 GUI 并补真实模型验收

- 用户已明确允许自行创建测试 session、操作本地桌面/浏览器；Claude 若仅模型受限可以先放，G04 正式发布暂不做。此前将 disposable ID、一般桌面访问和签名范围作为等待用户输入的事项不再成立。本轮先核对真实 cwd/origin、保留工作区及真实项目暂停状态。
- G01 在自有临时目录创建真实 ZCode 会话，使用授权 KeyDrop 条目完成一轮轻量响应。CLI 返回明确 ID、原生 directory 与自有项目一致；添加该自有 ID 的 active 指针时 helper 非零退出并保留所有数据，移除后仅对同一个真实 ID 调用既有清理入口。首轮发现 helper 返回成功但无外键 `input_history` 残留一行；相邻真实 schema 检查还发现侧栏 `task_group_members` / `task_group_admissions` 没有 tasks 外键。
- 修复在原双库事务/写锁内按明确 ID 同步删除这三类派生行，旧 schema 缺表兼容，已有表损坏则回滚所有删除并保留 durable retry。新增三条回归均先在旧实现失败，修复后 session-safety 22/22。再次用原生输出中的同一个自有 ID 调用修复 helper，会话、消息/part、session_entry、用量、输入历史及三种侧栏记录计数全为零；未删除其他会话。证据根 `/private/tmp/ck-local-closure-20261211-3lem2cpu` 的 `g01-deletion-before-fix.json`、`g01-deletion.json` 和 before/after 回归日志。
- 真实 CLI `--surface desktop` 没有生成该新会话的侧栏 task 行，不能把零行当作 GUI 删除成功。当前 dsh 原生 workspace 路线提供 archive/unarchive，保留历史/成员属于归档语义；未发现既有物理删除入口，没有恢复此前撤回的跨 JSON store 清库器。G01 的同一 GUI/完整 dsh 物理删除出口仍明确未验收。
- G03 真实 ZCode 最终回执已包含 camelCase provider usage，但 worker 只返回 response，账本也把 result 当 Claude 解析，造成有回执仍 unknown。新增回归先失败后修复：worker 只转发来源与三个计数字段，数值类型异常不回显原内容；worker/review 共用的账本解析识别 `source=provider` 和 `modelRequestCount`，费用没有回执继续 unknown。真实 production `headless_turn` 自动 admission/settlement 与原生 turn_usage 均为 15972 input、127 output、1 request；真实响应、单一账本行和无 pending reservation 均通过。证据 `/private/tmp/ck-g03-real-usage-20261211-vg_72iap/report.json`，无手动记账。
- G05 使用 cua-driver 直接操作当前安装的 CodingKeeper PID 6911 / layer 25 窗口 7580。窗口枚举漏掉该层、窗口输入无变化，桌面定向点击实际展开 22→540 点，后续观察到收起 22 点；截图、AX 和实际暂停列表已保存，收起计数为 Codex 待处理 3、ZCode 待处理 15。随后系统锁屏，IORegistry 明确 `IOConsoleLocked=true` / `CGSSessionScreenIsLocked=true`，而辅助功能/录屏权限为 true；窗口与桌面捕获均失败。受控等待/暂停及退出刷新因此尚未验证。测试登记的唯一自有项目已加锁原子移除，未动真实项目 halt/queue。
- G07 使用真实 production runner、真实 ZCode 模型及工具完成受控生命周期验收。第一轮仅在 wrapper 启动后强杀，不足以证明原生 worker 活动；第二轮明确等待 native tool_usage 的 Bash/running 后才 SIGKILL。135 秒活动样本全部 active、最大心跳年龄 26.82 秒，ck pause 1.61 秒停止；强杀后无 worker/registry 残留；同一个 native session 恢复完成两项 product.txt 提交，2 receipt/2 journal；180 秒 idle、36 样本、文件数 97→97、RSS 3004→3088 KB、无 stale 状态，最终锁/active leaf/自有进程清理通过。证据 `/private/tmp/ck-g07-real-model-20261211-tndfefpc/report.json` 与资源 CSV。独立审查使用确定性生命周期夹具，G08 另有真实模型审查；不是通宵 endurance。SIGKILL 后原生数据库保留一个 running 工具事件是 CLI 的历史状态，不代表存活进程，恢复成功与进程核对独立证明。
- 本轮临时 provider 配置已删除，没有修改用户 provider 配置；证据仅保留自有会话及脱敏元数据。Claude/default Pi hub 先搁置，签名/正式发布不属于本轮目标。源码变更须由本批完整 pre-commit full 验收后提交，离线结果不代替仍受锁屏影响的 GUI 项。

### 2026-12-11：解锁后补 G05 动态状态，修复退出快照残留

- 前一批 `9c15cbc` 已由真实 pre-commit full 提交，64 个检查齐全、无失败；隔离 HOME 下两项部署检查跳过，随后真实 HOME `watchdog-deploy` 32/32、无跳过。26 个不同 runtime 文件（清单含 27 条）、3 个 LaunchAgent 参数一致；仅原子同步三个 ZCode/usage helper，未重启已有 runner 或重载 launchd。证据 `/private/tmp/ck-local-closure-20261211-3lem2cpu/current-status.json`。
- 系统解锁后，已正式读取菜单栏当前截图/AX。自有 Git 项目 `ck-g05-owned-mvyq9pi8` 由真实 production headless runner 生成 `waiting_window`，面板收起时新增 headless 待处理 1 并显示“等待21:00”，展开 AX 同时包含该项目和等待原因；随后执行真实 `ck pause`，runner 退出并释放 owner，收起待处理数仍为 1、等待时间提示消失。受控 worker 仅本地 sleep，无模型调用，未修改真实项目暂停或队列。
- 后续系统再次锁屏（IOConsoleLocked/CGSSessionScreenIsLocked 均 true），桌面及窗口捕获失败，ZCode 的 AX 动作也因窗口无法解析被拒绝；未将这些动作计为通过。ZCode 4.2.0 已启动并读取真实任务列表，尚未创建新的桌面测试会话。受控项目在清理前保留在自有证据目录。
- 真实 runner TERM 检查发现 `runner.owner` 已清除但 `status.json` 仍为 active=true；共享 `loop_cleanup` 原先只清进程和 owner，面板需等 120 秒才刷新。新增回归先证明旧实现失败，再在完整 owner 锁内、释放 owner 前原子写停止快照，保留任务、tool、队列与 halt。覆盖真实 TUI/headless TERM、等待与暂停、旧 owner、新实例、缺失/损坏/过大状态、符号链接与 FIFO。SIGKILL 仍以心跳过期兜底。
- 本批完整验收、提交与必要本地同步以本轮证据 `/private/tmp/ck-ui-closure-20261211-mpsk2cr9` 的后续报告为准；同一 GUI 最终动态复验和 G01 侧栏删除没有通过证据前继续保留未完成。

- 修复后定向 burn-runtime 25/25、runner-boundaries 27/27 通过；TUI 回归在保存的 HEAD 源码上先失败。quick 五项执行成功（具体 SKIP 见 report），真实自有 runner 再次 TERM 后立即写 `active=false / phase=stopped / next_run_at=0`，队列 ready=1、halt 未创建，owner 已释放。自有测试项目退出后按 projects.lock 原子移除登记并保留状态证据；完整 pre-commit 在冻结本批源码后执行。


### 2026-12-11：真实桌面任务与退出清理完整门禁

- 直接使用 cua-driver 在自建 `g01-sidebar-project` 输入并发送带唯一标记的消息，ZCode 真实侧栏与 CLI 双库均生成同一 `sess_d8ec74f3-faba-4f3c-a2cd-4b97970aba03`，目录与输入内容逐项核验。默认 GLM 返回 `empty_model_response`，不是未发送；继续使用明确自有任务验证精确清理，桌面最终结果记录于 `/private/tmp/ck-ui-closure-20261211-mpsk2cr9/desktop-report.json`，截图集中于该目录 `cua/`。无需用户提供 ID 或代做桌面操作。
- G05 同一安装面板先显示真实受控 worker 的 headless 运行 1，TERM 后该运行项消失，原有 Codex/ZCode 待处理数保留；截图发生在停止后 83.19 秒，早于 120 秒心跳兜底，不据此宣称 2 秒刷新。仅清理两个明确自建项目；projects.lock 内原子移除登记后与原文件字节完全一致。
- 首次冻结源码执行真实 pre-commit full，发现空队列 idle 被退出结算覆盖、旧手动暂停夹具过早触发及慢 Git 夹具 wall-time 预算不足；在 24/64 后通过 isolator 正常取消，退出非零、cleanup_complete=true，未提交、未改门禁。日志保留于本轮 `precommit/`。
- 退出结算保留原有非活动 idle；两条 runner 的 active/waiting/parked 与 inactive/active idle 均有回归。暂停测试等待真实 worker 与后代就绪再发暂停，实测原夹具启动耗时 1.588 秒已超过旧 1 秒；慢 Git 的状态夹具保留真实 leaf 路径和 Git 调用断言，单独采用 30 秒上限。定向 burn-runtime 25/25、空队列 idle 与慢 Git 状态测试全部通过。
- 最终统一 full 与提交记录以本轮 `precommit-final-result.json` 为准，Swift 工具链与隔离 HOME 的实际 SKIP 分开报告；本地只原子同步变更 helper，不重启现有 runner 或重载 launchd。

- 桌面真实删除再次发现 `session_runtime_presence` 没有 session 外键：CLI 创建路线没有该记录，桌面任务同时有消息、用量、入组派生物和运行登记。原实现实际删除后只剩该运行登记；两条新增回归在旧实现均失败。将该表纳入同一精确 ID 事务，覆盖多 owner、其他会话同 owner 保留、坏 schema 回滚与 durable 重试，并扩展活动 retry 指针保护；修复后 session-safety 24/24。
- 对同一个明确自建桌面 ID 使用生产 helper 幂等补偿后，主会话及全部 13 个 session_id 子表、侧栏 tasks/分组成员/入组/purge 全部为零；其余会话和侧栏 ID 均保留。没有终止 ZCode 共享后台进程；锁屏期间不假称已看到侧栏消失，最终截图与模型返回边界仍独立记录。此前的第二次 full 因此在 5/64 主动取消，正式 report 为 cancelled/130/cleanup_complete=true，源码冻结期间没有变化，未提交。


### 2026-12-11：桌面补测尾项与 ZCode 0.18.4 模型切换兼容

- 延续同一证据根 `/private/tmp/ck-ui-closure-20261211-mpsk2cr9`。`029005a` 的真实 pre-commit full 64 项齐全、exit 0；Swift 原探针 SKIP 已通过显式 SDK 的源码 typecheck 与 desktop-audit 17 项补验，真实 HOME watchdog-deploy 32/32、26 helper 与三个已加载 LaunchAgent 参数匹配。原 full 的 SKIP 与补验不混写。
- 首个真实桌面 ID 已精确删除并在同一项目侧栏观察到“暂无任务”（`cua/53-get_window_state`）；G05 的等待、暂停和 TERM 退出刷新都有正式安装 GUI 截图，运行项在 83.19 秒后消失，保留 120 秒 SIGKILL 过期兜底边界。
- 第二个 GUI 自建会话首轮 deepseek 空响应；cpa/qwen 的真实 GUI 请求等待 134.39 秒后由 GUI 停止，原生状态 interrupted。私有续接诊断发现当前 ZCode 0.18.4 已把 `--prompt /model …` 作为普通消息发给旧模型，前述“校验失败所以未发请求”的判断据原生消息更正；诊断错误保留，不算成功模型回合，也没有发送待恢复的原任务。
- 对应两项回归在旧实现出现 1 error/6 failures，日志 `zcode-rpc-regression-before.log`。产品改走本地原生 `session/resume` 和 `session/setModel`，验证精确 ID/cwd、idle、registry 模型/reasoning、revision 与持久化结果；原生回调拒绝，协议失败不回退提示命令。新增及相邻回归包含错误目标、busy、模型不可用、未持久化、显式无效选项、输出/超时/子进程回收。
- 生产 helper 已在同一第二个会话成功切换私有 KeyDrop provider，消息数 19→19；之后 CLI 续接在 18.98 秒返回唯一 marker，原生 completed，input/output tokens 17203/57。路线是“GUI 创建/发送，CLI 续接成功”，不冒称完整 GUI 成功回合。证据 `g01-product-model-reply-report.json`；用户 provider 文件哈希不变，私有凭据已删除。
- 第二个 ID 通过生产 helper 精确删除，主会话、13 个会话派生表及四个侧栏表归零，其他 ID 全保留、durable 请求清除；`g01-followup-delete-report.json` 与超过 60 秒的 `g01-followup-no-reappearance.json` 核验不重生。当前只读核验系统锁屏，第二次删除后的 GUI 视觉复核和自建空项目侧栏移除仍待当前桌面可交互；不能用数据库零行代替该项。
- 本批继续由真实 `.githooks/pre-commit` 运行 full；冻结源码、最终提交、补验、原子安装同步和剩余边界统一写 `zcode-rpc-final-acceptance.json`。Claude/default Pi hub 仍按用户决定暂缓，G04 不签名/公开发布。

### 2026-12-11：原生模型协议的最终自动恢复与短临时目录

- `77ce91c` 由真实 pre-commit full 提交成功：64 项齐全，62 pass、1 pass_with_skips（隔离 HOME 的 watchdog-deploy 两项）、1 keys report；显式 SDK 的 Swift 检查通过，cleanup_complete=true，冻结源码无漂移。证据 `zcode-rpc-precommit-result.json` 与 `zcode-rpc-precommit/harness-terminal.json`，不将两项 SKIP 改写成通过。
- 进一步真实自动恢复发现，长隔离 `TMPDIR` 下 ZCode app-server 的原生 socket 报 `listen EINVAL`，在返回 session/resume 前关闭。独立原会话配置可成功，捕获自动恢复的原生 stderr 后确认路径长度根因；错误目标、busy 与 registry 保护继续保留。
- 两项新增回归在旧代码失败（`zcode-rpc-shorttmp-before.log`）；配置进程改用 `/tmp` 中 0700 的短私有目录，继承 provider 环境但仅对自有子进程覆盖 TMPDIR，成功、拒绝、超时与启动失败均回收。相邻 Codex relay 已采用同样短目录策略，无需重复修改。
- 最终生产代码真实验收 `/private/tmp/ck-keydrop-zcode-recovery-20261211-final-1g8b5_l9/report.json` 为 pass：一次 loopback 401 后自然 waiting_provider，原子更换有效 provider ID，原 sid `sess_61544b09-6453-4ce1-8e61-fd9836a61987` 自动返回 Cedar Lantern；只有一个原生会话，持久化目录和 provider 正确，没有 `/model` 提示，没有手动 resume/event；自有进程、临时凭据清理，用户配置哈希不变。此为本轮 ZCode G06 的最终自动恢复证据，不以此前单独 CLI 续接代替。
- 当前 CUA 再次确认 desktop_unlocked=false；第二个已删除 ID 的同侧栏视觉复核、空测试项目侧栏移除仍待桌面可交互。两个 ID 均已删除，不再 resume。Claude/default Pi hub 按用户决定暂缓，G04 不正式发布。
- 本批最终冻结 full、实际提交和本地安装同步写入 `zcode-rpc-shorttmp-precommit-result.json`、`zcode-rpc-final-acceptance.json`，原 full 和真实 HOME 部署补验分别保留。

### 2026-12-11：最终门禁中的队列夹具超时与子进程清理

- 短临时目录补丁的首次真实 pre-commit 在 prompts 审计中暴露 15 秒墙钟超时及临时目录仍被子进程写入的 teardown 错误；已在 32/64 后只取消自有 isolator，正式报告 `cancelled`/130、cleanup_complete=true，Git 未提交，冻结源码无漂移。证据 `zcode-rpc-shorttmp-precommit-result.json`、`/private/tmp/ck-tests-8vb_u6fq/report.json`；该轮不是完整通过。
- 受控原产品路径在 4.442 秒完成全部新增任务/燃料断言，未证明存在产品逻辑错误。独立进程树回归稳定复现夹具缺陷：原 subprocess.run 超时只杀父进程，自有子进程仍 alive（`prompts-fixture-cleanup-before.log`）。七个 shell 夹具共用私有进程组与有界回收，超时和正常退出都不留下本组子进程；回归同时核对无关进程存活。原完整队列场景保留业务断言，墙钟上限对齐相邻单任务场景的 30 秒。
- Swift 通用探针本轮超时 SKIP 如实保留；显式 SDK 的实际源码 typecheck 2.31 秒退出 0，desktop 专项补验 85.08 秒退出 0、无 SKIP。`zcode-rpc-swift-supplement.json` 保存命令、日志和 Swift 源码哈希。
- 最终冻结门禁与提交使用新路径 `zcode-rpc-final-precommit-result.json`、`zcode-rpc-final-precommit/`，保留前轮取消记录。最终安装核对、真实 HOME 部署审计、GUI 边界和证据总索引仍写 `zcode-rpc-final-acceptance.json`。


### 2026-12-11：完整门禁暴露审查进程组提前强杀

- 上一轮最终 pre-commit 已执行 64/64，唯一失败为 review-leaf 的 TERM 退出测试，Git 提交退出 1、本地安装未执行，cleanup_complete=true、冻结源码无漂移；watchdog-deploy 隔离 HOME 两项 SKIP 仍保留。证据 `zcode-rpc-final-precommit-result.json` 与 `zcode-rpc-final-precommit/harness-terminal.json`，不把失败门禁记为通过。
- 直接重复可复现 Codex/ZCode 在原 50 毫秒期限内来不及退出。新增经真实 launch/cleanup 登记的受控 worker，将 200 毫秒协作清理与忽略 TERM 分开验证；旧 helper 确定因强杀泄漏私有目录（`review-cleanup-grace-valid-before.log`），新 helper 按整组存活最多等待 2 秒再升级 KILL，不扩大进程所有权范围。
- review-leaf 26/26、相邻 leaf-runtime 40/40 通过，原临时目录回归也改为经过生产清理器；异常组回收、正常/超量输出 orphan、owner 死亡及无关进程保护均保留。
- 后续真实 pre-commit 使用独立 `zcode-rpc-closure-precommit-result.json` 与 `zcode-rpc-closure-precommit/`，保存本轮失败结果，成功后才同步 `ck-provider.py` 与 `ck-review-process.py` 的本地独立副本，再核对全部 helper 和已加载服务。GUI 使用当下 CUA 快照复核，结论保存在独立证据中。


### 2026-12-12：loop-daily 外层夹具墙钟收敛

- 上一轮真实 pre-commit 已完整执行 64/64，唯一失败为 `audit loop-daily`：两任务 provider-wait 场景在测试 `shell()` 的 15 秒墙钟上限触发 `TimeoutExpired`；失败证据为 `/private/tmp/ck-tests-guzs63ud/report.json`，产品虚拟时间线未报告断言失败。
- 最小受控复现以相同源码和场景连续通过两次（约 9.4/9.8 秒）；`loop-daily` 独立全套在调整前 42 项可复现超时，在调整后 42/42 通过。
- 仅将 `provider_timeline` 这组测试的外层 subprocess 等待上限从 15 秒调为 30 秒；产品 `CODEXC_TURN_TIMEOUT=10`、虚拟时钟、provider wait 不延长下一任务、队列和 receipt/halt 断言均未改变。该改动不是放宽产品回合预算。
- 旧红证据保留在 `zcode-rpc-closure-precommit-result.json`（64 项唯一失败 loop-daily）；新绿定向证据为本轮 `loop-daily` 42/42，随后须由新的真实 pre-commit full 重新验证整个冻结源码。

### 2026-12-12：提交后本机部署验收与当前剩余边界

- `6089a15ec7d624225711bc53319a4a18c19e0288` 已由本地真实 pre-commit 提交。`/private/tmp/ck-ui-closure-20261212-final/precommit-result.json` 与 `precommit/harness-terminal.json`：64/64 检查齐全、零失败；状态 `passed_with_skips`，唯一带 SKIP 的套件是隔离 HOME `watchdog-deploy` 的 2 项安装态探针，`keys` 是 report。它们不被记为覆盖；其后真实 HOME 补验单独运行。
- 更新本地 helper 前，安装副本与已知历史源码哈希完全吻合；旧文件备份在 `/private/tmp/ck-all-closure-20261206-eurti_pr/installed-helper-backup-20261212/`，随后同目录临时文件加 `os.replace` 原子替换。当前 `ck-provider.py` 与 `ck-review-process.py` 安装副本分别与 `6089a15` 源码哈希一致；共核对 26 个 runtime 文件，零缺失、零漂移。
- `python3 tests/watchdog-deploy-audit.py -v` 在真实 HOME 下 32/32、零失败、零 SKIP；结果日志为 `/private/tmp/ck-all-closure-20261206-eurti_pr/real-home-watchdog-deploy-20261212.log`。3 个已加载 LaunchAgent 的解析后 plist 参数与仓库模板匹配，`launchctl print` 参数亦匹配；观察时 watchdog 为 running，daily/alive 为 loaded、not running（不据此宣称定时任务本次已执行）。未重载服务；心跳采样年龄约 110 秒。摘要证据：`/private/tmp/ck-all-closure-20261206-eurti_pr/real-home-installed-verification-20261212.json`。
- 01:47 +08:00 的当前桌面复核确认 `IOConsoleLocked=Yes` / `CGSSessionScreenIsLocked=Yes`；CodingKeeper 进程已在运行但没有可寻址窗口，桌面截图失败。没有重启 App、尝试绕过锁屏或发送 GUI 输入。此结果不否定 2026-12-11 已通过的 G05 展开/收起、计数和 runner 退出刷新证据，也不把当前重试算作 GUI 通过。
- 总目标仍进行中：G02/G03/G06 中 Claude 与默认 Pi hub 的模型可用性按用户决定暂缓，G04 公开发布不在本地范围；G01 删除验收已闭环：最终同一展开侧栏可见自有项目/任务缺席，其他项目仍在；测试项目在盘点前已删除，所以没有独立“删除前空项目框”截图不构成缺口。直接 GUI 收到模型回答仍未验证（首轮报告为 `empty_model_response`，不能确认是余额限制），但原 ID CLI continuation 已取得 assistant marker，且这不影响删除契约验收。当次系统锁屏只阻止额外 GUI 操作，不撤销既有 G01/G05 证据；后续解锁补验另记。其余 G01–G10 状态以本表为准。


### 2026-12-12：最终证据归并与桌面回复边界复核

- 后续文档提交 `7fd8ea1`、`6679da6` 也各自通过真实 pre-commit full：64 项齐全、零失败；隔离 HOME 的 watchdog-deploy 仍有 2 项 SKIP，keys 仍为 report。成功后 scratch 自动删除，未留存这两轮完整报告/日志副本；保留“终端已观察到通过”的证据层级，不冒称有完整日志。运行源码相对 `6089a15` 无变化，其完整 stage 日志及本机补验另有独立归档。
- 纠正此前对 G01 的原因归属：`desktop-report.json` 的 `initial_model_outcome` 明确是 `empty_model_response`；后续同 ID CLI 回复成功有单独报告。最终侧栏截图中其他项目的余额提示不能作为自有测试回合失败原因。G01 删除契约与 G05 安装交互的通过结果保持不变，完整 GUI 成功回复仍未验证。
- 09:40 +08:00 复查系统已解锁。通过 cua-driver 后台启动当时未运行的 ZCode，窗口可截图但多次仍停在启动页，AX 中没有聊天内容；本轮没有发送输入或创建自有 session。补验前后 CLI/侧栏数量为 314→314、146→146，原有 ID 全部保留，provider 配置哈希不变，CUA 生命周期已结束。报告及截图：`/private/tmp/ck-ui-native-reply-20261212-dj211ljy/report.json` 与 `cua/006-get_window_state.png`。此为额外回复路径的实际未通过证据，不归因于模型余额，也不撤销先前 GUI 删除和计数验收。
- 最终本机证据索引：`/private/tmp/ck-all-closure-20261206-eurti_pr/final-acceptance-index-20261212.json`。分别记录源码提交、后续文档门禁、真实 HOME 32/32、26 个 runtime 文件/3 个已加载服务、G01/G05 正向证据与外部暂缓项；保留早先红灯报告，不覆盖失败历史。最后一次文档提交的实际退出码、冻结文件哈希和可保留日志随真实 hook 结果写入索引，不以计划替代通过证据。

### 2026-12-12：补齐新建任务空草稿的派生清理

- 继续桌面补验时，首次“新建任务”点击在用户的 `knowledge_base` 项目中留下了一个仅侧栏存在的空草稿 ID `sess_ea0b2fb9-71ec-4ad6-bc25-c3a7751da29b`；没有发送输入、没有 CLI `session` 行，也没有活动进程。按先看用户视图与精确 ID 原则，没有按标题或年龄扫描。
- 根因是 `ck-zcode-cleanup.py` 只清理 `tasks`、历史表和分组派生表，遗漏了同样没有外键的 `session_creation_commands` 创建幂等映射。新增三条先失败后通过的 `session-safety` 回归，覆盖跨 workspace 多映射、仅侧栏草稿和坏 schema 回滚重试。
- 修复后使用同一共享清理入口按精确 ID 清理该草稿：CLI 库仍为 314 条、侧栏库恢复为 146 条，原始 ID 集合无缺失/新增；`tasks`、`session_creation_commands`、分组派生表和精确 ID 进程均归零。私有证据：`/private/tmp/ck-ui-native-reply-20261212-dj211ljy/real-draft-cleanup-20261212.json`。
- 已将修复后的 helper 以新文件加 `mv` 原子同步到 `~/.codingkeeper/bin/ck-zcode-cleanup.py`，源码与安装副本 SHA 一致；用户 provider 配置及 `.codingkeeper` 的 queue/halt/active-leaf 状态保持不变。桌面直接收到模型回复仍因当前系统锁屏不可观测，未发送新的消息；该边界不影响本次删除清理契约。
- 本次源码修复提交前仍需执行真实 `pre-commit` full；此前 64 项 full 的历史结果不替代本次改动的门禁。


### 2026-12-12：ZCode 原生文件工具审查补验

- 对同一已验收候选与冻结证据，使用正式 `codexc-review-leaf --lane zcode`、KeyDrop 可用模型 `xing4.1-preview`，在隔离 HOME/双库内实际审查。一次完整捕获的原生回合耗时 38.59 秒、退出 0；11 次 `Read` 和 1 次 `Glob` 均完成，原生记录全部 `read_only=1`、`destructive=0`，无工具错误，最终 `BUGS: 0`。这补齐通用审查能力的原生文件工具证据，不增加原 receipt 中的审查轮数。
- 审查结束后通过生产清理入口回收隔离 session，主记录为零，无待清理请求，私有凭证已移除；该次审查前后用户配置、原任务源码、冻结证据和既有 acceptance 均未改动。已验收叶子的额外验证关闭用量写入，避免重写既有账本。
- 两次此前的私有验证器尝试未完整捕获原生工具记录，均不计作完整通过；另一次 Codex 原生文件工具探针在 160 秒超时，没有工具事件或最终结论，该路线仍未通过。生产代码未因验证器捕获问题而改动。
- 报告与原生工具记录：`/private/tmp/ck-zcode-native-review-20261212-gf7celq0/report.json`、`round1.native.db-capture.json`、`round1.final.txt`。私有归档位于 `~/.codingkeeper/verification/2026-12-12-local-closure/`，对应 `g08_native_zcode_review.json`、`g08_native_tool_capture.json`、`g08_native_final_text.txt`；总索引与 manifest 哈希已同步。凭证和会话原文不写入 Git。


### 2026-12-13：现有 test 项目的 GUI 原生回复与精确清理补验

- 按用户解锁后的授权，使用 `cua-driver` 操作已打开的 `test` 目录（实际 cwd 为 `/Users/wardonguo/Documents/work/code/AI/AIworkspace/test`，已有项目 ID `3d6c961e-9b78-4fb8-b1e1-329dc0b8c81b`）。没有为此次重试新建项目或目录，保留其既有侧栏名称 `ck-disposable-gui-reply`。
- 自有 session `sess_6deafe05-9cc8-448c-ab03-25013a4bc5b6` 在桌面原生对话中收到精确回复 `CK_GUI_OK_20261213_E0B69`；UI 显示 `GLM-5.4 最高`。assistant 原生创建至完成为 4.224 秒，`last_outcome=completed`，工具调用为 0，实际桌面截图与原生记录相互对应。本次输入存在后台投递延迟：前台重试后，发出的气泡含两份相同提示；不将其记录为单次无重复输入验收。
- 使用源码与安装 SHA 一致的生产 `ck-zcode-cleanup.py request probe`，仅回收上述会话及本次空草稿 `sess_dc8d7aee-9a12-46e0-a18d-cee9ab2ff515`，两次退出均为 0。独立只读核对双库 53 组 ID/关联列，主记录、消息、用量、历史、运行登记、分组和创建映射等均零残留；待清理请求为 0，未发现包含这两条 ID 的活动进程。相关状态和派生文件未命中；另外检查 dsh 的 238 个存储/会话文件，其中 81 个 zstd 解压后核对，零命中且无读取错误。工作区内无关的大型构建制品不当作投影检查对象。
- 清理后回到同一展开项目侧栏：AX 快照 `052` 和窗口截图 `053` 均显示本次测试任务已消失，原历史任务仍在。删除后的已打开详情一度保留旧对话缓存；不将该缓存视为仍存在的原生 session，也不据此重建或续接已删 ID。部分窗口截图与 AX 存在滞后，早期快照 `034` 仍可见任务，完整轨迹保留该现象，不以清理命令退出码替代最终侧栏证据。
- 基线和最终集合：CLI session 为 320→320，原 ID 集合完全保持；项目为 20→20，原 ID 集合完全保持；侧栏 task 为 148→149，仅新增一条同步回来的既有历史 session `sess_6af3fc6e-08fc-4274-bcfb-dd2ac3d30cf5`，其创建时间早于本轮，且已在初始 CLI 集合中。该任务不属于测试，已保留，不为凑总数删除。
- `config.json` 哈希保持；`provider_config.json` 在基线后发生内容变化（来源未判定）。本轮没有执行配置写入，保留当前值、不回滚，也不宣称所有配置哈希不变。CUA 生命周期已结束，自有 MCP 客户端已退出。
- 私有证据根：`~/.codingkeeper/verification/2026-12-13-gui-reply-unlocked-e0b69_pq/`，入口 `result.json`、`native-reply-result.json`、`sidebar-verification.json`、两张相关区域裁剪图及 `manifest.json`。只保留必要元数据和测试内容；无关桌面截图及注入上下文原文不进入公开仓库。旧总索引已关联本次结果，原有候选、账本与 receipt 不改写。
- 本轮没有 runtime/test 改动；只补实际验收与文档。GUI 补验记录先通过 docs 校验；本次与下述 Codex 补验文档合并提交，提交前由真实 `.githooks/pre-commit` 执行 full，不以已提交快照 `587d7c0` 的历史结果替代本次门禁。


### 2026-12-13：Codex 原生文件工具审查补验与文档归并

- 使用 production `codexc-review-leaf --lane codex`、真实 `codex-cli 0.177.1`，沿用用户配置的 `custom` provider、`gpt-6.1-sol` 和 `ultra` reasoning。审查在隔离 HOME、`--ephemeral --sandbox read-only` 下执行，180 秒上限内于 49.94 秒完成、退出 0，最终 `BUGS: 0`。私有包装器仅追加 `--json` 并保存原生事件，不提供工具结果或审查结论，production adapter 源码未改。
- 原生事件记录了 3 次成功命令，逐项读取 diff、baseline/candidate manifest、问候实现与测试/gate 的内容寻址 blob，以及原 gate 日志；3 次退出码均为 0。`turn.completed` 的 input/output 为 59711/1021 tokens，cached input 33732、reasoning output 373；不以这些额外审查用量改写原交付账本或 receipt。
- 历史候选的 manifest/diff 已按生命周期清理，因此从此前保存的完整内联 packet 重建一次性证据副本；重新验证 8 个 blob 的 SHA256，候选仍为 `75fbfbc062ba725945acc6804e70b1d223746ddd`。本次读取历史 gate 输出，没有重新执行 gate，也没有增加 receipt `6664d8b85357474c96f5c5c3db772297` 的审查轮数。重建副本、原候选的 receipt/journal/usage 及真实项目 queue/halt/active-leaf 均保持原值。
- 先前 Codex 探针在 160 秒超时，只有 thread/turn started，没有原生工具事件或最终响应；该失败原样保留，超时根因尚未确定。本次实际完成补齐该路线的验收，不据此宣称修复了一个 Keeper 代码缺陷，也不承诺未来 provider 调用均不会超时。
- 复测前后 Codex/ZCode 用户配置哈希一致，私有凭证、隔离 HOME 和包装器已回收，没有匹配的自有遗留进程。私有证据根为 `~/.codingkeeper/verification/2026-12-13-codex-native-closure-3s_6bgdn/`，入口 `result.json`、`configured-result.json`、原生事件与 `manifest.json`；总证据索引同步关联，历史失败不覆盖。
- GUI 与本次 Codex 的验收文档合并提交；本次实际 full 报告、各阶段日志、冻结文件哈希和最终 commit 写入私有总证据目录，仍保留隔离 HOME 的 SKIP 边界。当前未验仅为按用户决定暂缓的 Claude 有效 provider 回合/用量/恢复、默认 Pi hub 响应，以及未开展的通宵或六工具 endurance；G04 公开发布不在本次范围。
