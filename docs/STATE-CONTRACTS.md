# 状态与恢复契约

本页解释状态的写入者、读者和恢复边界。日常命令见 [运行手册](OPERATIONS.md)，整体流程见 [Harness](HARNESS.md)。本文不是自动清理脚本，不应据此批量删除真实会话。

## 写入原则

运行状态使用同目录临时文件加原子替换，避免读到半个 JSON 或半份队列。并发更新持有对应锁；原子替换本身不能防止两个写者互相覆盖。验收、人工暂停/复燃、TUI/headless 自动停炉及自动复燃都通过 `acceptance.lock` 排序；不要用裸 `touch`/`rm` 修改 `loop.halt`。锁文件与所有权元数据用途不同，不能只见 `loop.pid` 就杀进程或删锁。Shell 保持 Bash 3.2 兼容。

手工操作前确认真实项目路径、runner/worker 是否仍在运行、当前未提交内容及备份位置。读者包括 CLI、watchdog、桌面面板和其他会话；只改一个存储层不代表用户界面已同步。

## 项目级状态

| 路径（相对 `.codingkeeper/`） | 写入者 / 读者 | 恢复边界 |
|---|---|---|
| `queue.md` | enqueue / 验收事务 / runner / 人工 | 只有 `## ready` 未勾选任务执行；验收和 enqueue 共用 `acceptance.lock`，保留缩进合同 |
| `gate.sh` | 初始化与项目维护者 / runner | 必须核对真实项目命令和测试发现范围；占位文件不能提供验收证据 |
| `runner.lock`、`runner.owner`、`loop.pid` | 共享 runner 锁 / runner 与观察端 | 核实 PID 身份、owner token 与锁占用；不要凭陈旧 PID 终止别的进程 |
| `.review-groups.*/<pgid>.json` | 进程 supervisor 原子登记 / runner 清理与 owner 监测 | 记录 token、进程组及 owner 启动代次；owner 消失时 supervisor 先移除自身精确登记，再终止自有组，父目录仅为空时移除；不扫描删除兄弟登记，登记清理报错仍终止自有 worker |
| `status.json` | `ck-common.sh` / CLI、桌面、watchdog | 是观察快照，结合心跳、owner 与真实进程核对；不能单独证明任务验收 |
| `session-<pane>.json` | Codex 中继 / supervisor 与投递端 | `generation`、`attempt` 和进程出生标识约束原线程。断线或替换观察进程时留下带原线程/源文件/重试次数的 `disconnect` recovery anchor；自动恢复只允许原 owner 在原 pane、空输入和无人工暂停下有限重连。连接恢复后先读原回执，恢复失败仍保持 `waiting_transport`，由同一 anchor 继续退避重试；不把可恢复的连接问题升级为永久 `loop.halt`。会话锁内核对代次，已有人工暂停优先；已完成回执仍可只读核对。 |
| `provider-<pane>.json`、`provider-supervisor-<pane>.json` | watcher / TUI supervisor | 原子事件绑定本次启动代际与 pane/owner/项目及精确主 session ID（必要时含来源路径），只保存身份、来源与配置指纹，不保存密钥、提示词、响应或错误原文；旧代际不触发恢复，不能凭这些文件终止任意进程 |
| `loop.halt` | `ck pause` / `ck resume`、runner、watchdog | 写入、条件复燃与验收共用 `acceptance.lock`；人工暂停优先于自动复燃，先解释原因，再解除并按通道需要重启 |
| `quota-until` | headless 配额处理 / runner、watchdog | 持久化等待，不因服务重启清空；坏值须排障，不能视作已恢复额度 |
| `zcode-session-id`、`zcode-session-id.retry` | ZCode 适配器 / 下一轮 | 主 ID 优先，失败保留可续接 ID；归属无法核验时停止，确需重建先同时备份两份 |
| `dsh-session-id` | dsh 适配器 / 下一轮 | 保存本次结构化 session 事件的 ID；失败保留，不静默切新上下文 |
| `active-leaf.json` | leaf 生命周期 / 验收与证据保留 | 活动候选需要保留，不能当作过期缓存删除 |
| `evidence/<id>/session-rollover.json` | runner 经 `ck-leaf.py` 写入 | 在 `acceptance.lock` 内预留本工单唯一一次换会话机会。写入后中断也保留该记录。headless 的旧指针归档为同目录 `previous-session-id`，不清理历史或修改侧栏 |
| `evidence/<id>/noop.json` | 空闲回合 / 启动恢复 | 锁内复核无改动后记录工单和燃料绑定，随后结算游标、关闭活动工单。中断后可重放，不写 journal |
| `acceptance.pending.json` | `ck-leaf.py` / 启动恢复 | 校验叶子 ID、证据目录、manifest 指纹、任务绑定和精确队列跃迁后幂等补齐 queue/journal/receipt；证据叶子符号链接和外部队列冲突均拒绝并保留现场。pending、leaf 与 evidence 仍位于项目工作区；这些一致性校验不构成同一 OS 用户下的隔离或授权边界。 |
| `journal` | 验收事务 / status、morning、quality-trend | receipt 关联的验收记录；验收读写仅接受普通文件，拒绝符号链接和 FIFO；旧格式记录不能追溯成新式完整快照 |
| `evidence/<id>/`、`evidence/.blobs/` | leaf 快照与验证 / reviewer、维护者 | 每份证据含 `blobs/` 引用，共享内容在 `.blobs/`；保留基线、候选、输出与 accepted receipt，按源码权限保护 |
| `burn-cursor.json`、`fuel-packs.json`、`prompts/` | 燃料管理 / runner | 配置与轮转持久化；目录变化触发重扫，不能将等待燃料误当作正在调用模型 |

证据保留由实现核验引用再回收，不直接手动删除共享 blob。默认分别保留最近 50 份已验收历史与 50 份已完成的无改动记录；活动、pending 和未验收证据受到保护，journal 不随历史快照回收。单文件内容 blob 上限 16 MiB，快照内容 128 MiB，50,000 路径上限；超限与哈希策略见 [FUEL](FUEL.md)。

Runner 正常退出或处理 TERM/INT/HUP 时，先清理自有子进程，再在 `runner.lock` 内核对完整 owner PID/token，将已有普通 `status.json` 原子写为 `active=false`、`phase=stopped`、`next_run_at=0`，最后释放 owner；已经结束的 `active=false / phase=idle` 保持 idle。保留任务、工具、开始时间、队列及人工 halt 原因；旧 owner 不得覆盖替换实例。缺失、损坏、过大或非普通状态文件不阻塞 owner 回收，也不跟随符号链接写入。SIGKILL 无法执行退出清理，桌面仍以 120 秒心跳过期作为兜底。

燃料工单在 `active-leaf.json` 和 `leaf.json` 中记录相同的方向、令牌和 Prompt 哈希。验收事务校验预留，写入回执后结算令牌，再删除活动和 pending 状态。恢复时已结算的同一令牌幂等，不能消耗下一方向。普通配置变更和会话轮次耗尽的不同处理见 [Provider 恢复](PROVIDER-RECOVERY.md)。

## 全局与外部存储

| 存储 | 说明 | 修改约束 |
|---|---|---|
| `~/.codingkeeper/projects` | 物理路径去重的项目登记，配有 `projects.lock` | 锁内原子更新；迁移后核对旧路径、符号链接与重复项 |
| `~/.codingkeeper/codex-tui-review.projects` | 显式授权使用交互式独立审查的 Codex TUI 项目物理路径 | 每行一个绝对路径；设置不切换供应商；显式 reviewer 命令优先。移除项目须通过原子替换并核对其运行任务 |
| `~/.codingkeeper/*log` | watch、daily 与其他运维时间线 | `CODEXC_LOG_DIR` 可覆盖；日志不是验收 receipt |
| `~/.codingkeeper/zcode-cleanup/*.json` | 明确自有的 probe/review 会话 ID、数据库路径及运行进程代次；不含提示词/响应/凭证 | 同目录临时文件原子替换；`cleanup.lock` 串行删除，失败保留请求供 watchdog 重试；不按标题或年龄推断归属 |
| ZCode CLI `db.sqlite` | 会话持久化 directory/path 与关联数据 | 迁移与清理前备份，校验真实 schema；改工作目录外层 `cd` 不能修复 resume cwd |
| ZCode 桌面 `tasks-index.sqlite` | 侧栏任务与 workspace/automation 引用 | 与 CLI 库同步迁移或清理，避免侧栏残留与重新落回旧目录 |
| dsh 历史、投影与 workspace 成员 | 真实数据位置由 dsh 配置决定 | 清理实体时同步派生缓存与成员关系，回到同一用户界面验收 |
| launchd 与已安装脚本/桌面二进制 | 运行中的部署版本 | 修改源码不等于部署；按 [发布流程](RELEASE.md) 核对真实路径与版本 |

具体数据库路径、备份与迁移顺序见 [本地迁移](LOCAL-RENAME-2026-11-14.md)，静态接线由 `session-hygiene`、动态清理由 `session-safety`、会话归属由 `zcode-session` / `dsh-session` 等套件覆盖。不要把旧审计中的数据库路径或 schema 当作当前机器的唯一事实。

### ZCode 自动清理边界

自动回收仅接受本次 probe/review CLI 实际返回的明确 root ID。取得 ID 后立即记录 disposable 进程的 PID/启动代次；进程仍运行、active/retry 指针命中或归属无法确认时不删除。所有登记项目的指针均参与保护，不受 watchdog 三件套、临时根过滤或路径空白限制。

共享清理启用外键级联，附加侧栏库后先取得两边写锁再删除；对原生库中没有会话外键的 `input_history` / `session_runtime_presence`，以及侧栏没有任务外键的 `task_group_members` / `task_group_admissions`，按同一个明确 ID 在事务内同步删除，保留其他会话与项目级输入历史。旧 schema 可缺少这些派生表，已有表结构损坏则必须失败。任何锁/schema/路径错误回滚并留待重试，不创建缺失数据库。SQLite WAL 下不声称跨文件断电原子提交，durable 请求用于幂等重试与最终对账。请求完成前不删除请求文件。

旧标题匹配的历史记录和 worker 会话不再自动扫除。若 CLI 在输出可识别 ID 前退出，Keeper 无法证明该行归属，保守保留；需要按排障手册逐项核对，不能恢复宽泛标题 DELETE 来追求“零堆积”。

审查进程组清理由私有 token/PGID/启动代次登记限定范围。TERM 后按整个组而非仅 supervisor 是否存活等待，最多给予 2 秒以完成 usage 结算和私有临时目录清理；超时才 KILL 剩余组员。已退出 supervisor 的后代仍属于原登记组，无关组不受影响。

## 故障恢复顺序

1. 停止新的投喂，保存 status、halt、journal、pending、相关日志及 Git 状态；确认实际运行的是源码还是安装副本。
2. 根据 [排障手册](triage-playbook.md) 观察用户视图，再检查 owner、物理路径、时段、配额与会话归属。
3. 若存在 pending，先让正常恢复逻辑校验；冲突保留现场，不手工勾选队列来消除报错。
4. 会话迁移/清理同时核对真实存储与派生存储。源文件保留、界面无残留和新会话归属正确分别验收。
5. 重新运行对应回归与完整门禁；恢复真实服务属于部署操作，需要核对实际变更范围。

## 测试产物

`tests/isolate.py` 的 `/private/tmp/ck-tests-*` 属于一次测试的私有世界，不是产品状态。成功默认清理，失败或 `--keep-artifacts` 保留。`--report` 可以把结构化报告写到指定位置；日志路径只有在对应产物仍保留时可用。仓库内报告只能写到忽略的 `.codingkeeper/`，避免报告路径误覆盖源码。

### Codex/Pi 首轮日志创建与记账

原生 `thread/start` 响应可在日志文件创建前确认主会话 ID、项目及精确路径；绑定持久化仅保存 `new_thread` 布尔来源，不记录 RPC 原文。默认 `select`、watcher 和完成事件读取仍要求日志元数据吻合；仅投递入口 `select-feed` 可在当前存活 owner/supervisor/observer 与 generation 均匹配时使用尚未创建的新会话路径。`thread/resume`、`thread/fork`、过期代次和越界/符号链接路径不能使用该例外。

Pi 恢复事件同时接受原生 `--<encoded-cwd>--` 与历史项目目录布局，仍要求精确 ID/cwd 且解析后位于会话根内；不将相邻项目或指向根外的链接纳入。Pi 的首次日志路径由原生 CLI 创建，预留只采用当前存活 supervisor 明确自动分配的 `session_pending` ID 和原生项目目录；完成后从实际日志核对该 ID/项目。显式/恢复 ID 没有新建凭据时保持 unknown，不将其已有历史从零累计。

`usage.jsonl` 与未结算预留在同一项目用量锁内共同防止初始零基线被重复使用；发送失败或 owner 崩溃后仍保留这次记账，不假定请求未发出。日志创建后从同一文件描述符校验精确 ID、项目和主会话元数据，再抽取用量；没有回执则记录 unknown。预算拒绝发生在预留前，不消耗该会话的首次投递资格。

结算时，原生日志读取报错、费用无法换算、事件 ID 无法去重或 JSON 超过解析器嵌套上限时，账本记录 `usage_status=invalid`、`cost_status=unknown` 和一次请求，保留本轮实际退出状态。记账成功后才释放预留。账本写入失败会向调用方报错并保留预留，同一 token 重试只入账一次。

### Codex 原生 Unix 入口

Codex provider 热刷新另有一条 attempt 边界：每次自有 backend 启动都有独立 attempt 和 relay socket。替换前先完成 supervisor 的用户视图与配置复核；替换时旧 attempt 先失效，再创建新 attempt。旧 helper 的迟到退出或关闭不能清除、覆盖或使新 attempt 失效；新 helper 启动失败时两代 helper 和自有 socket 都必须回收。外部 endpoint/daemon 只可观察和转发，不能由该恢复路径重启或删除。

原生 relay 只连接该次启动明确选择的绝对 Unix 入口。入口可为指向 socket 的符号链接：先严格解析并固定目标，再核对 socket 类型；普通文件、断链与无效入口失败。退出只清理 Keeper 自己的 relay 和自有服务进程，不删除外部入口、链接或实际 socket。此边界由 `session-binding` 的真实监听/转发及清理回归覆盖。

远程恢复原 thread 时，relay 不重放仅用于创建 thread 的显式 sandbox/approval 参数；权限由原 thread 保持。原 ID、model/provider/目录选项继续传递，选项值与 `--` 后提示按原文保留；新建 thread 的显式权限参数仍传递给 Codex。

TUI supervisor 的退出回收不使用无限阻塞的 `waitpid`。TERM 的 0.15 秒宽限和 KILL 后最多 3 秒的有界回收期间继续读取自有 PTY，避免原生 CLI 的退出输出写满终端而阻塞退出；保留最终进程组 KILL，超时返回失败；relay/child 清理失败也不能跳过 PTY 关闭、终端/信号恢复和本代 provider 状态回收。只删除身份仍匹配的 event/control，不能清除其他代际状态。


### ZCode headless 的模型选择

ZCode 0.18.4 的 `--prompt /model …` 会进入模型回合，不能作为本地配置命令。恢复先在自有、限时限量的原生 app-server 上 `session/resume` 明确 ID，校验返回的项目、会话和 idle 状态，再用 registry 中唯一可用的模型及声明的默认 reasoning 调用 `session/setModel`；携带原生 revision，`persistAsWorkspaceLastUsed=false`。显式 reasoning 必须在原生可选项内，不降级猜测。原生交互回调返回不支持，不授予工具或审批权限，不发送 `session/send`。

成功响应后还需从只读 CLI 数据库核对原 ID 的 `runtime/model_selection`，才发送原任务。协议缺失、错 ID/cwd、忙碌、不可用模型、输出超限、超时和未持久化均保留任务；不能用普通提示回退或新建上下文。配置进程关闭输入后有 0.5 秒排空宽限，最后仅回收本次私有进程组，KILL 后最多等待 3 秒；不重启桌面或共享 daemon。

原生 app-server 会在 `TMPDIR` 创建 Unix socket；配置进程使用 `/tmp` 下权限 0700 的自有短目录，避免继承过长路径而在恢复前退出。该覆盖只传给本次进程，不改调用者环境或用户配置；成功、协议拒绝、超时和启动失败均清理私有目录及 socket。
