# 2026-12-13 全源码质量审查与修复

2026-12-13 已完成源码修复、离线验证及后续本机运行副本同步。基线为 `da8958f87ac0835bf54dd61a8950f9fe939adcaf`，结果对应本地工作区。

## 用户结果与验收条件

用户要求升级全部代码并确认没有 bug。本轮目标是基于当前源码复核关键执行路径、边界与安全性，修复能够复现且处于仓库承诺范围内的问题，为每项行为修复增加旧实现失败的新回归，并在修改后运行完整 `tests/run-all --profile full`。不能把有限审计表述成数学意义上的“零 bug”证明；真实 provider、桌面、安装与长时行为按实际执行证据标明。

## 源码审查阶段的范围与约束

- 从当前 `main` 的已提交源码开始；保留已有历史提交，不重写历史、不推送、不安装或发布。
- 物理 cwd 必须是本仓库，origin 为 `https://github.com/g8cc/codingkeeper.git`。
- 审阅控制器 shell/Python、Swift 桌面、打包安装及测试入口；对照 `AGENTS.md`、Harness、状态契约与既有计划，避免重复修已关闭问题。
- 当前 HOME 和仓库忽略区存在运行中的 CodingKeeper/`codexc`/watchdog 进程、真实队列/halt/status 与数据库 WAL。只读检查它们；不改动、清理、重启或向真实项目投递任务。测试必须经隔离 harness。
- 不执行真实模型调用、GUI 输入、LaunchAgent 变更、安装、签名或发布。行为修改用独立回归先证明旧源码失败，再修复共享根因并检查相邻路径。

## 步骤

- [x] 核对工作区、运行边界、测试清单并记录 quick 基线。
- [x] 按执行/调度、状态与会话、恢复/清理、用量/配置、桌面/安装、测试基础设施审阅当前实现及历史已关闭项。
- [x] 修复已确认的回归夹具重复键问题：新增 `python-static-audit` 后旧源码先失败，指出 `tests/usage-audit.py:296` 的 `id`、`sessionID`、`messageID` 重复键；删除重复字段后通过。移除 Ruff F 规则扫描发现的未使用导入/无效变量；不改运行协议。
- [x] 修复主会话识别、异常回执结算及 Python 语法检查遗漏，覆盖失败、重试、空结果与同批有效候选。
- [x] 更新状态契约、开发文档、计划导航与变更说明。
- [x] 在最终源码快照运行 full，核对完整性、退出码、SKIP 和清理结果。
- [x] 记录实际改动、验证范围和未覆盖项。

## 验证记录

| 源码状态 / 环境 | 命令或用户步骤 | 结果与证据 |
|---|---|---|
| 基线 | `tests/run-all --profile quick --keep-artifacts --report /private/tmp/ck-code-audit-baseline-20261213-143118.json` | `passed_with_skips`，exit 0；unit loop/headless、conformance、docs 通过；Swift trivial compiler probe 收到 SIGKILL/90 秒门限后 SKIP，故本轮 Swift typecheck 未覆盖。报告 `missing_checks=[]`、`cleanup_complete=true`、`cleanup_errors=[]`。另执行 `swiftc -frontend -parse desktop/CodingKeeperBar.swift`，语法解析 exit 0。|
| 修改后 | `python3 tests/usage-audit.py -q`；`tests/run-all --suite usage --suite python-static --keep-artifacts --report /private/tmp/ck-code-audit-usage-fix-20261213-152047.json` | 旧版回归失败：自循环 transcript symlink 令 `finish_native` 抛 `OSError(ELOOP)`，活动 attempt 残留、账本 0 行。修复后 usage 23/23、python-static 2/2 通过；目标 harness `missing_checks=[]`、exit 0、清理完整。此前其它相关目标套件也通过：provider-supervisor 52、session-binding 28、interaction 8、startup 23。Ruff F 类静态检查通过。|
| 中间 full | Python 3.12，`/private/tmp/ck-code-audit-final-20261213-152249.json` | 65 项均执行，`codex-watch` 一项失败，exit 1，清理完整。该用例独立运行 12 次通过。旧夹具仍查询宿主 `ps`，注入 `ps` 失败可复现空结果。原日志不足以确定当次宿主查询是否超时。改为隔离的 `ps` 和 `lsof` 后单测另验快照失败分支。|
| 会话与用量 | Python 3.12、3.14 分别运行回归，3.14 隔离报告 `/private/tmp/ck-code-audit-recheck-20261213-163033.json` | 旧版遇路径环或无效 cwd 中断候选选择，`parentThreadId` 子会话可被误选。费用溢出、不可哈希事件 ID、过深 JSON 可阻止结算。修复后 codex-watch 17、pane-rollout 7、usage 25、tui-usage 26、python-static 2 全部通过。另验了写账本失败后保留预留且可重试。|
| Python 检查 | 临时仓库运行 `harness-runner` 的语法错误注入用例和 `python-static` | 原 `syntax` 对 `ck-usage.py`、`packaging/release.py`、新增模块的语法错误均返回成功。改为自动发现后 Python 3.12、3.14 均正确拦截。补入无扩展名 Python 入口后 `python-static` 3/3 通过。|
| Swift 独立补验 | `swiftc -typecheck -sdk "$(xcrun --sdk macosx --show-sdk-path)" -module-cache-path <私有目录> desktop/CodingKeeperBar.swift` | 完整源码 typecheck 退出 0，耗时 95.3 秒。后续回归复用上轮隔离的编译缓存，设置 `SWIFT_GATE_PROBE_TIMEOUT=240`，保留仓库默认值。|
| 同一夹具对照 | Python 3.12 和 3.14 对照 Git 基线与工作区 | 两个版本都在原版复现会话选择及异常结算失败，修复后通过。对照输出为 `/private/tmp/ck-watcher-before-after-7glyp4fi.json` 和 `/private/tmp/ck-usage-before-after-2kcm8lns.json`。|
| 队列和时段 | Python 3.14 直接调用 `ck-leaf.py` 和 `ck-window.py` 的纯函数 | 2,112 次勾选仅改变预期任务，覆盖 LF、CRLF、代码块和多行续行。四个时区的 12,600 次时段判断符合工作日、周末和跨午夜规则，另核对截止或下一次开放时刻。固定种子 `20261213`，结果见 `/private/tmp/ck-audit-contracts-99gh_ixd.json`。|
| 最终 quick | `tests/run-all --profile quick` | Python 3.12.13，5/5 通过，无跳过，exit 0。报告 `/private/tmp/ck-code-audit-quick-20261213-163317.json`。|
| 最终 full | `tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-code-audit-full-20261213-163317.json` | Python 3.12.13，30 分 30 秒。`passed_with_skips`，exit 0。65 项按清单执行，63 项通过，`watchdog-deploy` 通过并跳过 2 个安装态用例，`keys` 仅报告库存。全部 52 个审计套件与发现清单一致。Swift 类型检查、桌面可执行审计、五组集成和故障注入均通过。`missing_checks=[]`、`cleanup_complete=true`、`cleanup_errors=[]`。日志在 `/private/tmp/ck-tests-k5qdb89j`。|
| 测试快照 | `shasum -a 256 --check --quiet /private/tmp/ck-code-audit-snapshot-20261213-163317.sha256` | 开始和结束时 212 个文件内容一致。另通过 `git diff --check` 和 Ruff F 类检查。测试结束后仅补记本计划的验证结果。本机临时目录中的报告和日志随系统清理可能失效。|

## 源码审查结束时的安装状态

`watchdog-deploy` 默认在未部署的隔离 HOME 中跳过运行副本和 plist 比对。另在含空格的独立临时 HOME 中使用模拟 `launchctl` 运行安装脚本，两项比对实际执行且通过。输出见 `/private/tmp/ck-watchdog-crosscheck-yrqt7vvc.json`。

真实 HOME 仅作文件比对。3 个 plist 与重定位后的源码一致。26 个运行文件中有 21 个与工作区一致，`ck-watcher.py`、`ck-usage.py`、`ck-config.py`、`ck-interaction.py`、`ck-session.py` 仍与修改前的 Git 基线一致。比对记录见 `/private/tmp/ck-code-audit-runtime-comparison-62yyj2ly.json`。本轮未部署、重启、推送或发布，保留项目 `loop.halt`。

本轮覆盖源码关键路径和离线测试。真实模型响应、实际桌面交互、launchd 已加载参数、长期运行及 Python 3.11 未在本轮验证。已覆盖场景未发现剩余失败，无法据此证明所有输入下均无缺陷。

## 后续本机同步与验收

用户随后要求同步本机运行副本。2026-12-13 19:06 至 19:10（新加坡时间），核对前述 full 快照，确认运行源码未再变化。部署前实装检查复现副本漂移，5 个旧文件均与 Git 基线一致。备份后在 `~/.codingkeeper/bin/` 同目录写临时文件并逐个原子替换，保留权限。备份、修改前后校验值、完整回归报告和实装验收日志保存在本机 `~/.codingkeeper/verification/2026-12-13-runtime-sync.JTh46S/`。其中 `backup/` 保留 5 份原件。

- 26/26 个运行文件与通过 full 的源码一致，33/33 个 CLI 软链接指向工作区。真实 HOME 下 `watchdog-deploy` 32/32 通过，无跳过，包含隔离 full 跳过的两个安装检查。
- 按 launchd 配置的 PATH 加载安装目录的辅助脚本，私有夹具中 `usage` 25、`pane-rollout` 7、`codex-watch` 17 均通过。另验证配置字段保留、人工占用的开始与结束，以及会话绑定的准备、查询和释放。
- 三项 launchd 作业的已安装 plist、实际程序和参数均与仓库模板匹配。看门狗 PID 78608 持有当前 `burn-watch.sh` 和锁，心跳从 19:05:12 更新到 19:10:21。daily 及心跳检查作业按时调度，采样时处于等待状态，上次退出码均为 0。
- 本次只更新按需启动的 Python 脚本。主脚本和桌面 Swift 源码未改，运行中的 `CodingKeeperBar` PID 6911 持有已核验的二进制与单实例锁。未重启服务或重新编译桌面，未强制触发定时任务。项目队列、`loop.halt` 和注册表的内容与文件标识均未变化。未推送或发布。
