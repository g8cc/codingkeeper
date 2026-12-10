# 2026-12-06 原生终端验收收敛

状态：已完成（本轮验收工具、永久回归、真实 CLI 本地夹具终端检查及 full 门禁）。承接 [安装执行链验收](2026-12-06-installed-closure.md)，桌面真实交互、在线模型和长时运行仍按独立边界跟踪。

## 目标与边界

修正原生冒烟在加载标题出现时提前停止等待，以及异常路径遗漏整体清理的问题；补可重复的失败回归、结构化报告和可选草稿/断开重连验证。真实 CLI 只输入未提交的草稿，不发送 Enter、提示词或模型任务。使用私有 HOME、XDG 目录、tmux socket 和项目，隔离真实认证配置及环境凭证。保留已有源码修改，不改真实队列、halt、会话指针，不安装、不提交或推送。

证据根：`/private/tmp/ck-native-closure-20261206-gsb89md9`，下述日志与报告位于其中的 `evidence/`。测试基础设施发生行为变化，本轮重新执行 full，未复用上一轮 full 代替验收。

## 步骤

- [x] 核对 cwd、origin、Git、前序计划及发布/排障约束。
- [x] 以假 CLI/tmux 可控复现加载标题提前退出、attach 失败漏报和异常清理遗漏；保留旧实现失败证据。
- [x] 修正共同根因：统一可用界面条件、受控等待和顶层 finally 清理，隔离环境凭证。
- [x] 补结构化阶段报告及可选草稿/换行/断开重连检查，失败不得当成功。
- [x] 运行新审计、相邻测试及 quick，再执行实际 Codex 私有终端检查。
- [x] 执行 full，核对完整性、SKIP、清理、最终源码哈希及原项目状态保护。
- [x] 更新文档与交接，记录 GUI/在线/长时等仍未完成的独立边界。

## 结果与未完成项

### 已复现并修正

- 旧实现的 5 项初始行为回归全部失败，见 `evidence/01-regression-before.log`；补齐可用界面等待、attach 存活校验、顶层清理和凭证隔离。
- 真实 tmux 证明 pane 目标必须为 `=mode:0.0`；显式粘贴边界配合 `paste-buffer -r` 保留 LF，不把换行转换成提交。
- 真实 Codex detach 时，tmux 已移除客户端但 attach 进程仍等待终端尾部输出；读取 1058 字节后退出，见 `15-detach-native-debug.json`。保留并注明 `14-detach-drain-repro.json` 是未复现的简化对照。
- 第二次 SIGTERM 打断最终清理的回归先失败、后通过，见 `21-repeated-cancel-before.log` 与 `22-repeated-cancel-after.log`；清理期间信号只记录取消状态，保留命令超时上限。

### 终端验收边界

无夹具实机检查的 direct 完成全部阶段；wrapped/daemon 在重连遇到真实登录门，保留 `18-real-native-final.json`，不能推断为草稿丢失。显式 `--local-fixture` 仅配置私有项目和 loopback provider，拒绝模型请求；最终版本再次完成三种实际 CLI 入口：启动、未提交双行草稿、detach 客户端退出、reattach 保留草稿全部通过；版本为 codex-cli 0.174.0、tmux 3.6a，本地请求列表为空，清理成功。见 `24-real-native-final.json`，原始产物 `/private/tmp/ck-native-tty-mhg6wud8`。

### 最终验证

| 检查 | 实际结果与证据 |
| --- | --- |
| 永久回归 | `23-native-audit-final.log`：21/21 通过；本轮 full 中再次运行也全部通过 |
| quick | `quick-final-report.json`：5/5 通过、零 SKIP；Swift 使用已预热缓存并实际执行 |
| full | `full-report.json`、`26-full-run.json`：2026-12-06 06:46:57Z–07:11:36Z，约 24 分 39 秒；58/58 齐全，56 `pass`、1 `pass_with_skips`、1 `report`，状态 `passed_with_skips`、退出 0；无失败/遗漏，`cleanup_complete=true`、`cleanup_errors=[]` |
| SKIP 与覆盖 | 仅 `watchdog-deploy` 在隔离 HOME 下的两个安装态探针跳过；syntax、desktop 和 Swift 审计实际通过。keys 为离线清单报告，不提交真实回合。真实 HOME 的安装验收见前序计划 |
| 源码保护 | `tested-source.json` 冻结 199 个仓库文件；full 后、更新本交接前全部哈希一致，见 `29-final-verification.json`；交接完成后仅允许本计划、计划索引与前序计划的后续链接变化 |
| 运行状态 | 157 个受保护 registry/queue/halt/会话指针条目无变化；23 个已安装 runtime 副本哈希与本轮前、源码一致，无须重装 |
| 原生清理 | 最终实际 CLI 产物无打开的进程文件，私有 tmux 已退出、loopback 服务端口关闭；本地请求列表为空，见 `27-native-process-cleanup.json`、`29-final-verification.json` |

测试日志保留了既有 watch-window 非 UTF-8 命令行夹具的一次 `ResourceWarning`；后续核对其 30 秒有界进程已退出，见 `30-bounded-fixture-observation.json`，未发现持续残留。

### 仍需独立完成

- 正式桌面 App 的真实展开/收起、计数逐项对应及 runner 退出后刷新；[安装验收计划](2026-12-06-installed-closure.md) 保持进行中。后台投递未能观察到展开，不足以证明真实鼠标操作存在产品缺陷。
- 真实 provider/模型响应与故障切换后的原会话连续性；需要独立真实调用授权，当前本地夹具结果不覆盖此项。
- 普适 pane/session 绑定、受控长时稳定性与资源曲线、六工具用量归因/项目硬预算、标准制品与升级通道，继续按前序计划跟踪。

本轮保留原有未提交改动，未改真实队列、halt 或会话指针，未提交、推送或发布。
