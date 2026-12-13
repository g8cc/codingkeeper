# 2026-12-06 安装执行链与原生界面闭环

状态：本计划的安装执行链与 G05 桌面交互验收已完成（截至 2026-12-12）。真实 CLI 无模型启动、桌面构建、展开/收起与计数/退出刷新已有实际证据；提交后真实 HOME 部署审计 32/32，26 个 runtime 文件及 3 个 LaunchAgent 均核对匹配。总目标其余边界见 [全部已识别事项闭环总目标](2026-12-06-complete-closure.md)，不在本子计划内提前关闭。

## 目标与边界

将已验证源码同步到本机安装，核对全部共享依赖、磁盘副本和已加载服务，补真实 Codex 无模型启动及当前桌面验证。运行脚本以新 inode 原子替换；操作前保存安装清单和回滚副本。真实 registry、queue、halt 与会话指针保持不变。未提交、推送或发布，未批量清理历史会话，未调用真实模型。

本轮续接仅补验收和交接记录，没有再改 runtime/test 源码；上一轮 full 所冻结的 16 个源码/测试/契约文件哈希全部一致。历史源码计划中的“未安装”是当时事实，本记录补记之后实际发生的部署，不改写历史结论。

## 步骤

- [x] 核对真实 cwd、origin、Git 状态、上一轮 57 项报告及贡献/排障/发布约束。
- [x] 发现缺失的清理 helper 与 daily/watcher/session 安装漂移；保留部署前失败证据。
- [x] 备份 29 个安装目标，记录 157 个真实 registry/queue/halt/会话指针条目，评估启动影响。
- [x] 补全软链、runtime 副本与桌面二进制，重新加载三项 launchd job，核对新 watchdog 进程和心跳。
- [x] 真实 Codex CLI 三种启动方式显示输入界面，全程使用私有 HOME/socket，不提交模型任务。
- [x] 构建当前桌面并启动正式已安装 App；实际看到计数条及刷新，记录后台输入限制。
- [x] 停止本轮启动的桌面/Cua 实例，移除临时验证入口，保留正式 App、新部署 runtime 和备份。
- [x] 完成桌面展开/收起、状态计数逐项对照及退出后刷新验收（2026-12-11 通过；详见总闭环计划和私有 desktop-report）。
- [x] 完成本轮文档门禁、差异检查与最终交接；后续真实桌面交互已于 2026-12-11 单独补验通过。

## 验证与证据

证据根：`/private/tmp/ck-installed-closure-20261206-9_nelfee`。临时目录不是长期归档，也未将含本机状态的原始快照提交仓库。源码基线为 `789d033bf5848ce40fde5bdd73fe13b0728759a4` 加当前未提交修改。

| 项目 | 实际结果与证据 |
|---|---|
| 部署前 | `01-deploy-before.log`：真实 HOME 的 watchdog-deploy 32 项中 1 项失败，明确指出 `ck-watcher.py` 运行副本漂移；两个安装位置均缺少清理 helper，另外存在 daily/session 副本漂移 |
| 备份与保护 | `04-install-backup-manifest.json`、`backup/` 保存 29 个目标及原权限/链接；`04-project-files-before.json` 保存 157 个受保护状态条目。未通过清 halt、改队列或会话指针制造恢复 |
| 实际安装 | 私有 `deploy-controlled.py` 停旧服务、原子补 helper 软链与桌面二进制，再执行 `packaging/install-watchdog.sh`。`05-deploy-result.json`：23 个 runtime 文件与源码一致，回滚错误为空；旧 watchdog PID 1149 退出，新 PID 50623 于本地时间 13:22:54 启动 |
| 实装回归 | `06-deploy-after.log`：`python3 tests/watchdog-deploy-audit.py` 在真实 HOME 下 32/32 通过，退出 0，无 SKIP |
| 最终服务检查 | `16-final-runtime-verification.json`：23/23 runtime 一致，helper 软链正确，三个已安装 plist 的配置值与模板一致，三项已加载参数全部匹配；watchdog PID 50623 正在执行安装路径。2026-12-06 14:09:20 +08:00 采样心跳年龄约 55 秒。daily/alive 已加载但采样时未运行，符合按时调度，不能据此宣称其下一次真实执行已验收 |
| 核验工具的失败记录 | `15-final-runtime-verification.json` 保留首次最终核验失败：将 plist XML 字节相等误当作配置相等。watchdog-alive 仅排版/键序不同，部署前备份也如此；解析后的配置值和加载参数一致。后续 `16` 改用语义比较，未改产品或放宽实际参数断言 |
| 真实 CLI 启动 | `02-native-startup-result.json` 与 `02-native-startup.log`：codex-cli 0.174.0，直接 `--no-daemon`、包装 `--no-daemon`、包装默认 daemon 三种方式均成功，退出 0。私有产物 `/private/tmp/ck-native-tty-ixwqatl6` 的三份完整屏幕均含 `› Ask Codex to do anything`。只证明启动/输入界面可见，未验证模型响应、换行、detach/reattach 或 provider 故障恢复 |
| 当前桌面构建 | `03-desktop-build-result.json`：当前 `desktop/CodingKeeperBar.swift` 优化编译成功，耗时 16.996 秒；已原子安装，二进制 SHA-256 为 `b39ffc5f32ed387563b54c954603be172ddad45288a0789a81fbe029b8dae9f5` |
| 实际桌面显示 | 正式 `~/Applications/CodingKeeper.app` 的 launcher 指向当前安装二进制，启动 PID 90114 持有 `desktop-instance.lock`。初次 AX/截图失败；本轮新快照成功：`11-gui-state-final.png`、`12-cua-01-get_window_state-0.png` 实际显示 Codex/ZCode 计数条，`12-cua-03-get_window_state-0.png` 显示计数随真实状态变化。尚未对每项计数逐一核对，不能用画面变化代替计数正确性验收 |
| 桌面交互边界 | 同一持久 MCP 连接内先快照再后台点击；首次被 `capture_frame_mismatch` 拒绝，重新快照后第二次事件投递但效果为 `unverifiable`。后续截图 `12-cua-05-get_window_state-0.png` 仍为收起态，因此展开/收起未通过。未改用前台或 AppleScript 绕过限制；此结果不足以证明真实鼠标操作有产品缺陷 |
| 临时 GUI 清理 | `14-owned-gui-cleanup.json`：核对 PID、启动时间、命令与私有 bundle ID 后，SIGTERM 停本轮桌面实例 90114，注销私有验证 bundle，移除 `~/Applications/CodingKeeperClosureValidation.app` 临时软链，停止本轮启动且无其他 MCP 客户端的 Cua PID 46164。正式 App 和证据目录保留，错误为空；`16` 再次确认两个 PID 已退出、临时链接不存在 |
| 状态与源码保护 | `16`：157 个受保护状态条目无变化；上一轮 full 冻结的 16 个 runtime/test/契约文件无哈希变化，安装桌面与本轮构建产物一致 |
| 完整源码门禁 | 复核 `/private/tmp/ck-runtime-closure-20261206-han3v53v/full-report.json`：57/57 齐全，54 pass、2 pass_with_skips、1 report，退出 0，无遗漏/失败，清理完成。SKIP 为冷启动 Swift syntax 探针超时、隔离 HOME 下两个实装探针；desktop 审计及完整 Swift typecheck 实际通过。本轮真实 HOME 的 32 项实装回归补齐安装证据，不改写原 full 的跳过记录。没有 runtime/test 变化，因此没有重复运行相同冻结源码的 full |

本轮文档补验：`python3 tests/docs-check.py` 通过；`tests/run-all --suite docs --keep-artifacts --report …/evidence/17-docs-audit-report.json` 的 5 项测试通过，退出 0，无 SKIP，隔离环境清理完成。`19-final-static-checks.json` 记录已跟踪/暂存差异及 5 个新增文件空白检查全部通过。首次 `18` 静态核验把 no-index 新增文件的差异退出码 1 误判为失败，原始记录保留；独立内容检查确认没有对应空白缺陷，未为此改动源码。最终工作区仍保留原有未提交改动，本轮只修改本记录和计划索引。

## 下一步与验收出口

1. **桌面真实交互**：在允许前台操作或有人在场的环境，使用正式已安装 App，验证点击展开/收起、等待/暂停计数逐项对应以及 runner 退出后的刷新。当前后台路径未取得这些证据，计划保持进行中。
2. **在线模型与 provider 恢复**：需独立真实调用授权，记录当前 CLI、provider 变化、失败事件与原会话 ID 连续性；无模型启动和离线夹具不能代替。
3. **普适 pane/session 身份**：daemon 不暴露文件或 OpenCode 同 cwd 多会话时仍保守等待。继续按适配器实现明确绑定，不能退回按最新文件猜归属。
4. **长时与产品化**：受控稳定性/资源曲线、六工具用量归因/项目硬预算、标准制品/升级通道仍独立跟踪，不因本机同步成功而宣称完成。

新增行为修复继续遵循先失败回归、再修复、相邻场景与 full 完整验证。当前没有为了自动化验收而改造桌面实现，也没有执行真实项目会话清理。

## 后续验收记录

[原生终端验收收敛](2026-12-06-native-tty-closure.md) 已补齐真实 CLI 在本地 provider 夹具下的双行草稿、detach/reattach 与清理验证，三种入口通过且无模型请求；其 58 项 full 无失败。该后续证据不改变本计划中桌面真实交互和在线 provider 仍待验收的状态。

## 2026-12-12 续接验收补记

- 本计划原先待验的 G05 展开/收起、实际计数和 runner 退出刷新，已在 2026-12-11 使用正式安装桌面完成；截图与结构化结果见 `/private/tmp/ck-ui-closure-20261211-mpsk2cr9/desktop-report.json` 及该目录 `cua/`。此为后续实际证据，不将 2026-12-06 当时未通过的后台点击改写成成功。
- `6089a15` 的真实 pre-commit full 为 64/64、零失败；仅隔离 HOME 的 watchdog-deploy 两项 SKIP，细节见 `/private/tmp/ck-ui-closure-20261212-final/precommit-result.json`。提交后 `python3 tests/watchdog-deploy-audit.py -v` 在真实 HOME 下 32/32、无 SKIP；本机 26/26 runtime 文件与源码一致，3 个已加载 LaunchAgent 的 plist 和加载参数均与模板匹配。两个更新 helper 已备份并原子同步；服务未重载。私有证据：`/private/tmp/ck-all-closure-20261206-eurti_pr/real-home-installed-verification-20261212.json`。
- 当次桌面在 2026-12-12 01:47 +08:00 被系统锁定，CUA 无窗口且截图失败；本轮未重启 App 或尝试桌面输入。这不撤销既有 G05 通过结果。G01 删除后的同一展开侧栏已有最终截图与双库证据；测试项目在盘点前已删除，故无单独“删除前空项目框”截图不作为缺口。GUI 原生成功回复尚未验证（首轮原报告为 `empty_model_response`，不归因于其他项目的余额提示），但其原 ID CLI continuation 已成功；该回复路径与本计划的 G05 安装交互验收分开记录。后续 09:40 +08:00 系统已解锁，后台启动 ZCode 后仍停在启动页，未发送输入或创建 session；补验双库 314→314、146→146，provider 配置不变，证据 `/private/tmp/ck-ui-native-reply-20261212-dj211ljy/report.json`。

## 2026-12-12 派生清理补丁与安装同步

- 真实桌面补验产生的唯一侧栏空草稿暴露 `session_creation_commands` 无外键映射未随任务删除的问题；源码 helper 增加同一精确 session ID 的删除，新增三条 session-safety 回归并先在旧实现上复现失败。
- 修复后的 `ck-zcode-cleanup.py` 已通过新文件 + 原子 `mv` 同步到 `~/.codingkeeper/bin/ck-zcode-cleanup.py`；同步前保留副本，源码/安装 SHA 一致。watchdog 进程未被重启，现有 queue/halt/session 指针未改。
- 真实空草稿已通过共享清理入口精确回收，CLI 314、侧栏 146，原有 ID 集合完全保持；创建映射及其它该 ID 派生行归零。原始结果与安装同步证据保存在 `/private/tmp/ck-ui-native-reply-20261212-dj211ljy/`，不写入 Git。
- 本次变更的完整源码门禁仍以提交前真实 `.githooks/pre-commit` 为准；系统锁屏导致的直接 GUI 模型回复继续列为未验证边界。


## 2026-12-13 GUI 原生对话补验

在已有 `test` 目录和项目中，正式 ZCode GUI 已收到精确 assistant marker，原生回合 4.224 秒完成、无工具调用。本次创建的两条自有会话经生产清理入口精确回收；双库 53 组关联核对均为零，同一展开侧栏的测试任务已消失，原项目及历史任务保留。后台输入延迟造成提示重复、删除后的打开详情缓存、侧栏同步导入一条历史任务和 provider 配置期间变化均按实际观察记录，不将任何一项隐去以凑验收结果。详细 ID、集合变化、截图与私有报告见[总闭环计划补记](2026-12-06-complete-closure.md)。此前“GUI 原生成功回复尚未验证”为历史状态，本次补齐该项；Claude/default Pi hub 与长时边界保持不变。


## 2026-12-13 Codex 审查路线与最终文档门禁

production `codexc-review-leaf --lane codex` 已使用真实 Codex CLI 完成原生文件工具审查：隔离 HOME、只读 sandbox，3 次读取命令成功，49.94 秒退出 0，最终 `BUGS: 0`。此项使用经哈希核对的历史证据副本，不重跑原 gate、不改写原 receipt；前次 160 秒超时的原因仍未确定。本次没有 runtime/test 源码改动或新的安装同步，GUI 与审查补验文档由真实 pre-commit full 一并验收，完整日志及提交信息归入私有总索引。证据入口与剩余边界见[总闭环计划](2026-12-06-complete-closure.md)。
