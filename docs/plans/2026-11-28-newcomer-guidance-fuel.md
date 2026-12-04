# 新手引导体验燃料

状态：燃料实现与测试清理修复已在 `d8ca4f6` 完成本机 full、提交门禁及同 SHA 远端 CI。残余暂停恢复测试预算问题继续按[专项计划](2026-12-04-validation-fixture-budget.md)闭环。开始：2026-11-28；续接：2026-12-04。

## 用户结果与验收条件

所有通用、领域和项目自定义燃料在涉及用户可见流程时，都会要求检查新手是否能独立完成首个有用结果；有证据的具体阻碍要补足可执行操作、预期反馈和安全恢复路径。专门的 `onboarding` 方向从干净环境走通首次使用。纯后台或无适用路径的任务可以说明不适用，不为凑任务创造 UI 或教程。

通过 `prompts show` 验证专门方向和共同约定，并覆盖通用、领域、自定义燃料；目标测试全绿；完整门禁无失败，环境性跳过需用独立补验关闭。

## 范围与约束

- 实现入口：`ck-prompts.py` 共享任务合同、`onboarding` 与 `guided-onboarding` 配方。
- 回归：`tests/product-fuel-audit.py`、`tests/prompts-audit.py`、`tests/fuel-extension-audit.py`。
- 更新当前燃料、架构和操作文档；保留日期历史审计结论。
- 修复验收中实际复现的 Swift 测试门禁计时进程残留，仅涉及 `tests/swift-gate.sh` 与其回归，不改运行时或超时预算。
- 不调用真实模型或修改其他项目运行状态；完成验证后按用户已有授权提交。
- 核对源码入口与已安装燃料副本，必要时仅原子同步本次修改，不重装或重启服务。

## 步骤

- [x] 阅读现有燃料实现、测试、文档和仓库约束。
- [x] 增加新手方向与跨来源共享约定的回归，并确认旧实现失败。
- [x] 完成配方、共享合同和活动目录数量更新。
- [x] 更新当前文档、目录总数与轮转计数。
- [x] 运行目标回归：`product-fuel` 13 项、`prompts` 17 项、`fuel-extension` 20 项均通过；`tests/docs-check.py` 通过。
- [x] 运行 full；56/56 检查齐全、零失败，53 pass、2 pass_with_skips、1 keys inventory report，清理完成。首轮 syntax 的冷缓存 Swift/AppKit probe 在默认 90 秒内超时，被 harness 标记 SKIP；watchdog-deploy 在隔离 HOME 预期跳过两项真实安装探针。随后使用 full 产生的模块缓存，以 `--strict-skips` 单独重跑 syntax，实际 typecheck 通过且 0 SKIP；真实 HOME 部署审计 32 项通过、0 SKIP，关闭这三项环境覆盖缺口。未提高超时或降低断言。
- [x] 复跑上次 Claude 场景 15 与 Pi 场景 14：本次通过；旧日志已清理，根因仍未确认，不做无证据的运行时修改。
- [x] 补齐双语 README、变更记录与实际轮转/入队的共同约定回归。
- [x] 完成两项独立只读复审；新手燃料、Swift watchdog 修复均无阻止提交项。安装源/运行副本 22/22 哈希一致，三个 launchd 作业加载参数与 plist 匹配，未重启服务。
- [x] CI attempt 2 的 busy-pane 失败已定位为续接准备期间写入 `loop.halt` 后缺少最终停炉复查；新回归在旧实现下稳定失败，增加停炉复查后与原 busy/manual-halt 场景均通过。
- [x] 提交 `06df19c` 的远端 CI 发现 Codex watcher 回归等待第二个 CLI 启动超时。补充 artifact 后定位并用闸门稳定复现 rollout 文件事件水位竞争：ready 日志先发布，随后 `stat` 将尚未处理的新事件计入历史水位。将水位采样移到 ready 发布前，旧顺序回归失败，新顺序连续 5 次通过；provider-supervisor 34 项通过。
- [x] CI run `46883638911` 对 `a07e507` 的唯一失败是 OpenCode XDG 私有 watcher 用例超时；artifact 显示 watcher 已 armed、CLI 仍存活、没有 provider error 事件，但未保存临时 DB 和 watcher 环境，无法从旧证据定因。
- [x] 加强 XDG 回归：断言 watcher 子进程实际收到由 `XDG_DATA_HOME` 解析出的 `OPENCODE_DATA_DIR`，assistant error 行确实写入目标 SQLite；失败诊断额外输出实际 `ck_tool_snapshot` 结果、数据目录和数据库行。成功路径仅做轻量数据库断言，避免扰动 watcher 时序。没有据旧 artifact 推测运行时代码缺陷。
- [x] 2026-12-03 目标复验：`python3 tests/provider-supervisor-audit.py` 34/34 通过；XDG 用例、detached status writer 相邻用例均通过。原始 CI 交接超时未在本机复现。
- [x] 对当前工作区运行 `tests/run-all --profile full --keep-artifacts`：56/56 顶层检查齐全、0 失败、cleanup 完成；53 pass、2 pass_with_skips、1 keys inventory report。随后用 full 生成的模块缓存运行 strict syntax（0 SKIP），并在真实 HOME 运行 `watchdog-deploy-audit.py -q`（32/32、0 SKIP）。未提高超时或降低断言。
- [x] XDG 诊断已提交为 `ccdee36` 并推送；远端 run `47033513558` 仍仅 XDG 用例失败。新 artifact 确认 watcher 目录、SQLite 错误行和实际 snapshot 均正常，外层 standalone 日志早于内部历史水位就绪日志，支持测试过早放行这一竞争路径。
- [x] 用首次 snapshot 闸门在 Claude、Pi、OpenCode 三条共用路径稳定复现旧测试失败（3/3）；将就绪条件改为工具、pane 和历史水位完成的精确日志后，同组 3/3 通过。相邻 tool-watchers 审计同步精确匹配；未修改运行时或放宽任何超时、交接和清理断言。
- [x] 本机定向复验：provider-supervisor 34/34、tool-watchers 6/6、strict syntax 0 SKIP、真实 HOME watchdog-deploy 32/32 且 0 SKIP。独立只读复审无阻止提交项。
- [x] 首次提交门禁收集了 56/56 项检查，但因正常假 tmux 清理超过 5 秒、假 ps 查询超过 3 秒而拒绝提交；没有修改超时或产品行为。为 harness 成功用例补齐仅失败时的诊断，原样隔离复跑 harness 10/10、interaction 8/8 通过；强制 tmux stall 探针确认仍然失败，并完整保留清理错误、调用记录和报告。两次正常命令超时未复现，深层原因不作无证据结论；首轮失败报告保存在证据目录。

本轮提交由 pre-commit 强制运行 `tests/run-all --profile full`，推送后按该提交的完整 SHA 核对 GitHub Actions；历史 CI 结果不替代新提交验收。

### 2026-12-04 完整复核与测试清理

- [x] `b6c4ec4c898f12122fd8ec1bbe8e6c34637c844a` 已推送；远端 run `47245109630` 为同一完整 SHA，56/56 检查齐全、54 pass、1 pass_with_skips、1 keys report，退出 0、清理完成。隔离 HOME 跳过的两项部署探针已在真实 HOME 补验通过。
- [x] 为保留完整本机证据重新执行 full，56/56 齐全但仅 `loop-daily` 两个恢复场景超过原 15 秒；其余通过，cleanup 完成。首次失败报告及日志保留，不用远端绿灯覆盖。
- [x] 私有无追踪探针复现 review/manual 超时：14、15 秒时 Bash 仍存活，已完成恢复和两次审查，正在真实 `ck-leaf.py accept` / Git；排除该轮暂停循环卡死和 Bash 已退出后的管道孤儿。相同流程其他轮为约 8–11 秒；具体额外耗时来源尚未确定。
- [x] 证明独立清理缺陷：原 `subprocess.run` 超时后子进程仍存活；候选私有进程组清理通过，但复审又证明启动窗口的 SIGINT 可逃过清理。两者均保留负例，不将清理缺口当成原 15 秒耗尽的根因。
- [x] 比较提前结束验收后空轮询、消除 banner 重复状态写：减少 Python 启动，但同环境计时没有证明改善原超时；不据猜测修改产品运行时。
- [x] 首版候选由正式入口定向运行：loop-daily 33 项、harness 10 项、isolate-cleanup 2 项通过，退出 0、无 SKIP、清理完成；此结果不替代正在补齐启动取消窗口的最终候选验收。
- [x] 最终候选补齐 SIGINT/SIGTERM 启动、通信与清理期间的取消回归，以及 EPERM 下进程检查损坏输出的失败语义。首版候选在新增的启动中断、损坏检查输出共 6 个子场景失败；修订后 8/8 项通过、0 SKIP，独立只读复审无阻止项。原 15 秒、非零退出和清理失败语义保留，无关进程保持存活，两种旧 signal handler 均恢复。
- [x] 最终候选正式目标通过：loop-daily 36 项、harness 10 项、isolate-cleanup 2 项；quick 严格模式 5/5 检查通过且 0 SKIP。两份报告均退出 0、无缺项、清理完成。
- [x] 对最终候选运行 full：56/56 检查齐全，54 pass、1 pass_with_skips、1 keys report，退出 0、无缺项、清理完成。唯一 SKIP 为隔离 HOME 的两项真实安装探针；原 15 秒下 loop-daily 36 项及四工具/headless 集成均通过。原失败证据继续保留，不将本轮通过当作其额外耗时已定因。
- [x] 真实 HOME 补验 `python3 tests/watchdog-deploy-audit.py -q`：32/32 通过、0 SKIP，关闭隔离安装探针覆盖缺口；严格 quick 中真实 Swift/AppKit typecheck 也通过且 0 SKIP。未安装、重启服务或调用模型。
- [x] `d8ca4f6` 提交门禁强制 full 完整 56/56 检查、零失败，提交树与受测暂存树一致。
- [x] 同一完整 SHA 的远端 run `47321195766` 成功；56/56 检查齐全、全部退出 0、清理完成。唯一隔离 HOME 的两项安装跳过已有真实 HOME 32/32、无 SKIP 补验；本地/远端 main 一致。
- [x] 交付复核发现应继续关闭的历史 15 秒测试预算敏感性，原因分析、受控旧失败/新通过及 Git 覆盖补齐转入[专项计划](2026-12-04-validation-fixture-budget.md)，不以这次绿灯冒充原因已修复。

本轮持久证据位于 `~/.codingkeeper/verification/2026-12-04-final-closure/`（旧 SHA full、CI、私有负例与性能对照）及 `~/.codingkeeper/verification/2026-12-04-loop-fixture-cleanup/`（新候选正式验收）。真实模型、在线 provider、桌面 GUI 和长驻服务重新加载仍未作为本轮验收结论。

## 验证记录

| 源码状态 / 环境 | 命令或用户步骤 | 结果与证据 |
|---|---|---|
| 修改前基线 | `python3 tests/product-fuel-audit.py ProductFuelAudit.test_newcomer_guidance_is_actionable_and_shared_across_fuel_sources` | 失败：现有 `onboarding` 没有干净环境验收，共享任务合同也没有新手引导要求。 |
| 修改后 | `python3 tests/product-fuel-audit.py`; `python3 tests/prompts-audit.py`; `python3 tests/fuel-extension-audit.py`; `python3 tests/docs-check.py` | 全部通过：13、17、20 项回归；文档检查通过。
| 2026-11-28 full（前轮交接记录） | `tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-20261128-newcomer-guidance-full.json` | 失败：Claude 场景 15 未停炉、review 调用 0/2；Pi 场景 14 未验收、调用 3/4。2026-12-02 核对时原临时报告和日志已不存在，不能据此确定根因。 |
| 2026-12-02 重新复现 | `tests/run-all integration --keep-artifacts --report /private/tmp/ck-20261202-integration-repro.json` | 5/5 通过、退出 0、清理完成；四工具的场景 14 均为 4 次审查后验收、场景 15 均为 2 次后停炉；私有产物 `/private/tmp/ck-tests-ie3zj46g`。 |
| 2026-12-02 配方边界与投喂复核 | `python3 tests/product-fuel-audit.py`; `python3 tests/docs-check.py`; `git diff --check` | 收紧 guided 起点的回归先因缺少“安装配置完成后”失败，修改后 13 项通过；docs 与 diff 检查通过。新增实际 reserve/complete、显式筛选、同名项目覆盖、enqueue --prompt 内容验证。 |
| 2026-12-02 Swift 门禁回归 | 旧实现最小复现、`tests/run-all --suite swift-gate --keep-artifacts --report /private/tmp/ck-20261202-swift-gate-report.json` | 旧实现捕获输出分别等待 4.402/4.094 秒，普通文件输出仍有计时 PID 残留；新实现 7 项通过。根因是只终止 watchdog shell，sleep 子进程仍持有输出管道。补足 TERM/INT 下子进程终止与回收，保留默认 90 秒及错误返回语义。 |
| 2026-12-02 真实 Swift 补验 | 使用已完成编译的私有缓存运行 `tests/run-all syntax --strict-skips --keep-artifacts`，不改变默认超时 | syntax 通过，无 SKIP，退出 0，清理完成；持久报告 `~/.codingkeeper/verification/2026-12-02-newcomer-guidance-fuel/syntax-final-report.json`。 |
| 2026-12-02 provider race 修复 full | `tests/run-all --profile full --keep-artifacts --report ~/.codingkeeper/verification/2026-12-02-newcomer-guidance-fuel/full-racefix-report.json` | 56/56 检查齐全、0 失败、退出 0、cleanup 完成；54 pass、1 pass_with_skips、1 keys inventory report。integration 5/5 与 provider-supervisor 34/34 均通过。隔离 HOME 下 watchdog-deploy 两项探针跳过；随后严格 Swift syntax 无 SKIP、真实 HOME `watchdog-deploy-audit.py -q` 32/32 无 SKIP。日志与 scratch 保存在报告引用的路径。 |
| 2026-12-02 Swift 与文档补验 | `CK_CLANG_TEST_CACHE=<full 的 swift-cache> CK_SWIFT_TEST_CACHE=<full 的 swift-cache> tests/run-all syntax --strict-skips ...`; `tests/docs-check.py`; `tests/run-all --suite docs ...` | syntax 真实 typecheck 通过且无 SKIP，首次完整 docs 检查及最终 docs 套件均通过。模块缓存只复用编译产物，未略过 probe 或目标源码 typecheck。报告 `syntax-final-report.json`、`docs-final-report.json`。 |
| 2026-12-02 安装与运行状态 | 原子替换 `~/.codingkeeper/bin/ck-prompts.py`；`python3 tests/watchdog-deploy-audit.py -q`；哈希比较与只读 launchctl 核对 | 仅同步此前漂移的 prompt 文件；源/运行文件 22/22 一致；真实 HOME 审计 32/32 通过、0 SKIP。三个 LaunchAgent 的加载参数均与 plist 一致，watchdog running，两个定时作业当时 not running；未重启。安装前副本 `ck-prompts.before.py`，哈希前后记录在 `runtime-before.json` / `runtime-after.json`。 |
| 2026-12-02 provider handoff 竞争回归 | 旧实现：`python3 tests/provider-supervisor-audit.py ProviderSupervisorTests.test_manual_halt_during_resume_preparation_cancels_handoff`；新实现：同命令及 busy-pane 场景 | 旧实现失败：OpenCode 原 CLI 在 API 准备挂起时用户创建 `loop.halt`，准备结束后仍被停止并启动续接 CLI。新实现最终停止检查重新读取 `loop.halt`；新回归与原 busy/manual-halt 场景及 34 项 provider-supervisor 审计全部通过。 |
| 2026-12-02 安装副本同步与补验 | 原子替换 `~/.codingkeeper/bin/ck-tool-supervisor.py`；`python3 tests/watchdog-deploy-audit.py -q`; `CK_CLANG_TEST_CACHE=/private/tmp/ck-tests-i8x19f0c/clang-cache CK_SWIFT_TEST_CACHE=/private/tmp/ck-tests-i8x19f0c/swift-cache tests/run-all syntax --strict-skips ...` | 安装前备份 `ck-tool-supervisor.py.before-2026-12-02-provider-racefix`；源码与运行副本 SHA-256 一致；32/32 真实 HOME 部署审计通过，无 SKIP；Swift syntax 严格补验通过，无 SKIP。未重启服务。 |
| 2026-12-02 首次推送及远端 CI | commit `06df19c7a1fe559dc853300f0c0a9acba8a1d845`; run `46859801612` | run 失败，仅 `audit provider-supervisor` 中 `test_private_codex_watcher_handoff_and_recovery_confirmation` 未在 12 秒内观察到续接 CLI 启动；其余 audit、四工具 integration、headless、fault injection、conformance 与 docs 检查通过。artifact 在 `/private/tmp/codingkeeper-ci-46859801612/`。检查后用闸门把测试事件插入 `main rollout` 与 `stat` 水位采样之间，旧实现稳定漏掉事件；采样先于 ready 日志后，同一测试连续 5/5 通过。 |
| 2026-12-03 最终验收与远端 CI | `a07e50785c15a714ed7266c8666126ec3ac036e2`; run `46883638911` | CI 唯一失败为 OpenCode XDG 私有 watcher 用例；旧 artifact 未保存 DB/环境，不能定因。本地回归已补路径、事件行、快照及 watcher 环境断言。provider-supervisor 34/34、full 56/56 顶层检查零失败；strict syntax 无 SKIP，真实 HOME watchdog-deploy 32/32 无 SKIP。新的诊断提交及其远端 CI 待验。未验证真实模型/API 回合、在线 provider 健康、已安装桌面点击交互或长时运行。 |
| 2026-12-03 full 与环境补验 | `tests/run-all --profile full --keep-artifacts --report ~/.codingkeeper/verification/2026-12-03-opencode-xdg-ci/full-report.json`; strict syntax report `syntax-strict-report.json`; `python3 tests/watchdog-deploy-audit.py -q` | full 56/56 检查齐全、0 失败、退出 0、cleanup complete；53 pass、2 pass_with_skips、1 keys report。syntax strict 通过、0 SKIP；真实 HOME watchdog-deploy 32/32 通过、0 SKIP。两个隔离 HOME/冷缓存 SKIP 均有独立补验。full scratch `/private/tmp/ck-tests-8wego448`。 |
| 2026-12-03 readiness 竞争收敛 | 首次 snapshot 闸门；`python3 tests/provider-supervisor-audit.py`；`python3 tests/tool-watchers-audit.py` | 旧宽匹配稳定失败 3/3，新精确匹配同组通过 3/3；provider-supervisor 34/34、tool-watchers 6/6。证据目录 `~/.codingkeeper/verification/2026-12-03-watcher-readiness/`；新回归只在三个普通工具用例启用，不覆盖 XDG 环境探针或 detached status writer 的 Python wrapper。 |
| 2026-12-03 环境补验 | 复用已生成的模块缓存运行 strict syntax；真实 HOME `python3 tests/watchdog-deploy-audit.py -q` | 真实 Swift/AppKit typecheck 通过、0 SKIP；部署审计 32/32、0 SKIP。未修改超时或重启服务。 |
| 2026-12-03 首次提交门禁 | `git commit` 触发 `tests/run-all --profile full` | 56/56 项齐全、52 pass、2 fail、1 pass_with_skips、1 keys report；清理完成。harness 正常假 tmux 清理超时、interaction 假 ps 查询超时；其余检查包括 provider、四工具及 headless 集成、故障注入和 conformance 通过。报告 `full-first-failed-report.json`、日志 `pre-commit-first-failed.log` 保留于本轮证据目录，提交被正常拒绝。 |
| 2026-12-03 两项超时复验 | `tests/run-all --suite harness --suite interaction --keep-artifacts`；受控强制 stall 诊断探针 | 两组 10/10、8/8 通过，退出 0、清理完成；正常超时未复现。强制 stall 仍使退出码为 1，新增诊断含 launcher、假 tmux 调用及内层报告；未放宽超时、断言或失败退出。报告 `harness-interaction-recheck-report.json`。 |

## 复审与安装核对

- 独立只读复审确认共享约定覆盖 `show`、实际轮转、显式筛选、项目覆盖和入队，通用/领域/自定义来源均不能绕过；两条上手方向职责分开，数量和阈值一致。
- Swift 门禁独立复审无必须修改项；Bash 3.2.57 语法与 7 项回归均通过。真实 Swift 补验也已通过。
- 本机 `ck prompts show guided-onboarding` 已看到同步后的新内容；燃料副本与 supervisor 运行副本已原子同步，运行审计通过。三个 launchd 已加载参数均与安装 plist 匹配；watchdog 正在运行，daily 与 alive 为定时作业的非运行状态。本轮未重启服务。
- 前轮运行时修复已包含在 `ba57aa4`、`06df19c`、`a07e507`；本轮新增 XDG 诊断和非 Codex 就绪竞争回归，仅修改测试。远端旧失败证据保留在 `/private/tmp/codingkeeper-ci-47033513558-verified/`。

## 交接与未解决项

暂未执行真实用户访谈、桌面交互或在线模型回合；该燃料要求用干净环境/本地模拟验证，不把这些未做的研究作为结论。
