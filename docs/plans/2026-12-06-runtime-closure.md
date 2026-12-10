# 2026-12-06 会话安全与调度闭环收敛

状态：已完成（本轮源码修复、永久回归与隔离验证；实装/GUI/在线及能力缺口见下文）。基线：789d033；承接 [源码审计](2026-12-06-source-review.md)。保留此前两份未提交审计文档。

## 目标与边界

优先修复审计确认的会话误删、派生清理与双库失败、daily 子代理干扰，以及同 cwd 多会话身份缺口。先加入永久回归并在旧代码上证明失败，再修改共享机制，最后运行 quick/full。会话选择无法证明归属时停止，不用 mtime 猜测。

不安装/重载真实服务、不清理生产会话、不调用真实模型、不自动清除项目 halt、不改写真实队列；不提交或发布。预算计量、正式分发、真实安装/GUI/在线验收仍需独立收敛；Swift 源码类型检查和离线桌面审计已有本轮成功证据，不能据此冒充实机验收完成。

## 步骤

- [x] 核对 cwd/origin/Git，阅读贡献、排障、Harness、状态与既有审计。
- [x] 清理安全：永久行为回归先红；删除仅凭明确自有 ID，不凭标题；失败可追溯、可重试，所有活链保守保护。
- [x] 关系一致性：共享清理协议、有效级联与双库失败回归；不创建不存在的生产数据库。
- [x] daily：父已完成/较新子失败的回归先红，再统一有效主会话选择。
- [x] 会话身份安全收敛：优先使用目标 pane 进程文件证据；多候选不猜最新。已补真实私有双 pane 检查；daemon/OpenCode 的普适精确自动绑定仍是未解决项，不冒充已完成。
- [x] 目标套件、quick、full 与文档检查；记录完整计划项、退出码、SKIP 和清理结果。
- [x] 复核 diff、已安装副本漂移/真实验收边界及剩余工作。

## 验证与证据

证据根：`/private/tmp/ck-runtime-closure-20261206-han3v53v`。回归只使用私有 HOME、数据库、进程及 tmux 夹具，不调用模型。

| 验证 | 结果与证据 |
|---|---|
| 旧实现删除/选择/daily | `01-session-safety-before-physical.log`：6 项方法含 8 个失败断言，覆盖正常/活链误删、派生残留、锁定差异、daily 误投喂和三工具多会话选择 |
| 旧 daily 冷启动 ID | `03-daily-id-before.log`：按预期失败，仍用 `resume --last` |
| Codex watcher 年龄回退 | `22-age-fallback-before.log` 按预期失败；`23-codex-watch-final.log` 11 项通过。目录歧义先于年龄检查，不能先过滤旧记录再猜新记录归属 |
| 原选择器进程绑定 | `05-pane-binding-before.log`：Codex/Claude/Pi 三种目标均失败 |
| disposable 崩溃保护 | `07-disposable-crash-before.log`：原 capture 无持久归属，按预期失败；后续新增 capture 和 review 两入口的在途崩溃回归 |
| 新机制时区边界 | `16-owner-tz-before.log`：发现并修复开发迭代中进程启动时间受 TZ 影响的问题；现在统一 UTC，避免 shell/launchd 时区差异误判 |
| session-safety | `19-session-safety-final.log`：19 项通过，含 FK、单库锁/schema/缺失、WAL 部分提交对账、active/retry、非法 ID/链接、进程生存与被杀、两入口持久归属、daily 和进程文件选择 |
| 相邻目标套件 | loop-daily 37、codex-watch 11、review-leaf 22、watch-window 48、install-deps 4、session-hygiene 5、zcode-session 23、tool-watchers 6 项均通过；日志 `09`–`15` 及 `18` |
| quick | `quick-report.json`：5/5，退出 0，Swift SKIP，清理完成；属于迭代验证，后续细化由 full 重新覆盖 |
| 真实私有 tmux 双 pane | `real-pane-selection-result.json`：Codex/Claude/Pi 各 A/B 六次准确选择，OpenCode 两次歧义拒绝；8/8。真实 tmux/文件描述符、假 Python Agent，非真实 CLI/模型验收 |
| 初次 full | 补齐同根因的年龄回退修复前主动取消；`full-initial-cancelled.json`：9 个已完成检查无失败，退出 130，清理完成。保留证据，不计作通过 |
| 当前 Swift 补验 | full 内 desktop 审计实际编译并运行通过、无 SKIP；另用该私有 cache 对完整 `desktop/CodingKeeperBar.swift` 执行 `swiftc -module-cache-path … -typecheck`，1.135 秒退出 0，无 stderr，见 `swift-typecheck-result.json`。未安装或运行真实 GUI |
| 最终 full | `full-report.json`，产物 `/private/tmp/ck-tests-d8juw35e`；2026-12-06 03:28:58Z–03:56:41Z，57/57 顶层检查齐全：54 `pass`、2 `pass_with_skips`、1 `report`；状态 `passed_with_skips`，退出 0，无失败/遗漏，`cleanup_complete=true`、`cleanup_errors=[]`。syntax 冷启动 Swift 探针超时、隔离 HOME 的 watchdog-deploy 两个实装探针跳过；keys 仅列清单，不调用模型 |
| 工作区快照 | `tested-source.json` 的 16 个 runtime/test/契约文件哈希经 full 后核对全部一致；`26-closure-result.json` 汇总最终报告哈希、完整性、清理和补验。不能把基线 HEAD 的历史 CI 冒充本次未提交改动的 CI |
| 最终静态检查 | `python3 tests/docs-check.py`、已跟踪与新增文件 whitespace 检查通过；证据 `25-final-static-checks.json`。只修复计划末尾空白，不改写历史审计结论 |

## 已实现的变化

- 新增 `ck-zcode-cleanup.py`：仅登记可识别的 probe/review root ID，原子保存请求，进程 PID/UTC 启动代次与所有登记项目的 active/retry 指针参与保护。worker 与未知历史不自动删除。
- CLI/侧栏两库预先获取写锁并启用外键级联；单库问题回滚并明确报错，不创建缺库；WAL 跨文件崩溃不声称绝对原子，保留请求用于幂等对账。
- probe 每次尝试均清理，capture 取得 ID 即登记；review 仍以原 CLI 为直接子进程，在途登记、失败退出也清理，保留原 timeout/进程监督语义。
- daily 共用主会话元数据过滤，排除子代理/多主歧义，冷启动用明确 ID，等待中选择变化则不投喂。
- TUI 进程文件证据优先；目录回退只接受唯一候选，不按 mtime 选兄弟会话。安装链接、语法清单、状态/运维/Harness/测试及商业化文档随代码更新。

## 剩余与未验证边界

- 本轮是会话安全闭环，不是全部产品路线完成。没有普适的 pane/session 原生协议绑定；daemon 不暴露文件或 OpenCode 同 cwd 多会话时仍保守等待/停靠，唯一候选回退也不等于 pane 身份的完整证明。
- 历史 title sweep 可能已留下的孤儿、未知来源会话不批量清理；取得可识别 ID 前异常退出的记录无法自动证明归属。需要按用户视图、真实 schema 和备份进行独立处置。
- 本轮不部署，已安装 watchdog/daily 等副本不应宣称已修复。需要按 RELEASE 流程安装、核对加载参数并实机确认；不要清真实 halt 或队列伪造恢复。
- 当前源码的 Swift/AppKit 编译与离线桌面行为审计已有本轮成功证据；冷启动 syntax 探针仍有 SKIP，不能把它的环境标签当作已确定根因。当前已安装桌面点击、真实 provider 故障切换原会话续接、受控长时稳定性/资源曲线与价值验证仍未完成。
- 六工具用量归因、项目硬预算、标准制品与升级通道仍待独立实现；仅修正了陈旧商业化文案，不改变授权或发布版本。
