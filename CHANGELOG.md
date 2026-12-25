# Changelog

## 2026-12-14 Codex 交互审查与复燃恢复（未发布）

- 修复硬链接受限文件系统的证据 blob 降级写入；硬失败与冲突仍停止。
- 明确分类服务商的交互客户端策略 403；仅在用户级物理路径 allowlist 命中的受管 Codex TUI 项目，启用独立只读审查 pane。显式 reviewer 优先，不切换供应商；项目恢复后再次读取 allowlist。
- 复燃已完成的真实 worker 回合时保持 gate 捕获的候选固定，核验完整完成回执内容而非文件大小，并在阶段结束后释放旧回执固定。
- 审查 repair 状态及时显示；输入框启动重绘期间等到 ready 才预留用量或提交，整体复用 90 秒 ready deadline。
- 回归覆盖服务商拒绝、同尺寸回执改写、late candidate、下一任务、repair 状态、allowlist 优先级及交互输入/用量边界。

## 2026-12-13 会话轮次续接与燃料验收（未发布）

- 新增 `agent-delivery` 和 `product-journeys` 两个可选包，共 10 个方向。内置目录共 140 项，默认通用目录仍为 45 项。
- Codex 循环投喂为长文本显式标记粘贴边界，避免终端同时读取正文和回车时只留下草稿。
- 受管 Codex 和内置 ZCode/dsh worker 收到明确会话轮次上限时，默认允许每张工单换会话一次。保留原任务、修复反馈和验收基线。重复触顶或无法核实归属时暂停。`CODEXC_SESSION_ROLLOVER=0` 可以关闭。
- 无改动回合独立关闭，真实验收与燃料游标共同恢复。TUI 和 headless 共用证据行检查。tmux 同步本次选择的方向、领域包和换会话开关。
- 三个初始化入口统一探测测试和生成首张只读工单。精简燃料合同，明确用户结果和停止条件。状态页显示暂停建议，晨报区分决策、复核和待分类项。

## 2026-12-13 会话识别、用量结算与 Python 回归检查（未发布）

- Codex watcher、loop 和 daily 统一排除仅带 `parentThreadId` 的子会话。候选路径成环或工作目录损坏时跳过该候选，保留同批归属明确的会话。pane 缺少打开文件证据时继续拒绝历史会话。
- 修复原生回执不可读、金额换算溢出、事件 ID 格式错误或 JSON 嵌套过深导致用量预留残留的问题。异常回执按费用未知入账，账本写入失败时保留预留供重试。
- `syntax` 自动编译根目录、打包和测试目录中的 Python 模块。新增 `python-static` 审计检查重复字典键，修正 OpenCode 用量夹具的三个重复键。Codex 会话发现测试改用独立的进程树与打开文件夹具。
- 清理 Python 控制器与测试代码中的未使用导入和无效局部变量，不改变运行协议或测试行为。

## 2026-12-12 完整门禁收敛（未发布）

- 上一轮完整 pre-commit 已执行 64/64，但 `loop-daily` 的两任务 provider-wait 回归在 15 秒墙钟上限超时；受控单测在真实虚拟时钟下通过，未发现产品预算错误。
- 将该测试场景的外层夹具等待上限调整为 30 秒，保留产品 `CODEXC_TURN_TIMEOUT=10`、虚拟时间线、队列验收、receipt 和 halt 断言；`loop-daily` 单套件 42/42 通过。

## 2026-12-11 ZCode headless 恢复模型协议（未发布）

- 修复审查进程组收到 TERM 后仅 50 毫秒就被强杀，导致私有提示及输出临时目录来不及清理。按整组存活情况给予最多 2 秒协作退出，再回收忽略 TERM 的剩余进程；回归经过真实私有登记与清理入口，覆盖延迟清理、无关进程保留以及 Codex/ZCode 两车道。
- 完整门禁发现 prompts 夹具超时后只杀父进程、子进程继续写临时目录。七个 shell 场景统一使用私有进程组与有界清理，新增旧红新绿的子进程/无关进程保护回归；完整队列场景保留业务断言并对齐相邻的 30 秒测试上限。
- 修复继承过长 `TMPDIR` 导致原生 app-server 创建 Unix socket 失败、自动恢复提前退出的问题。每次配置使用自有短目录并在成功和各类失败后清理；真实 401→waiting_provider→更换 provider→原 ID 自动成功已通过，未手工 resume，用户配置未变。回归使用真实 Unix socket 绑定，覆盖长路径、权限、拒绝、超时和启动失败清理。
- 真实桌面补测发现 ZCode 0.18.4 将 headless 的 `/model …` 当普通提示发送给旧模型。恢复改用私有 app-server 的 `session/resume` 与 `session/setModel`，只在原会话、原项目且空闲时切换；由原生 registry 提供默认 reasoning，携带 revision，并再次核对持久化选择。不支持的协议、模型或显式选项失败后保留原任务，不回退到提示词命令。
- 回归覆盖普通提示误发、原生客户端回调、错误会话/目录、busy、不可用模型、错误回执、未持久化、超时/超量输出与子进程回收。真实同一 GUI 创建会话的生产 helper 切换前后消息数保持 19，随后 CLI 续接返回指定文本；临时凭据清除、用户配置哈希不变，并通过生产清理器移除双库全部派生记录。
- 首轮同一侧栏“暂无任务”已取得截图；第二次成功回复后的侧栏视觉复核受当前系统锁屏限制，独立记录。前批 64 项 full、Swift 显式 SDK 补验和安装态验收保留原证据，本批冻结快照由实际 pre-commit full 后提交。

## 2026-12-11 runner 退出状态与桌面会话清理（未发布）

- 修复 runner 收到 TERM 等可处理退出后仍保留活动或等待快照，导致桌面最多 120 秒继续显示运行/未来恢复的问题。共享退出逻辑在确认 owner PID/token 后、释放锁前原子结算状态，覆盖 TUI 与 headless。
- 保留任务、工具、队列、已结束的 idle 状态和人工暂停原因，拒绝旧 owner 覆盖新实例；缺失、损坏、符号链接及 FIFO 状态不阻塞进程清理。SIGKILL 仍依赖心跳过期。新增真实 runner/driver 退出与相邻错误分支回归，旧版先失败。手动暂停测试改为等待真实 worker 启动后发出暂停；刻意注入慢 Git 的状态测试单独使用有界预算。

- 直接在 ZCode 桌面创建并发送临时对话，发现真实桌面独有的 `session_runtime_presence` 无外键登记残留；将同一明确会话 ID 的全部 owner 登记纳入双库删除事务。新增精确清理和 schema 回滚/重试回归，保护其他会话与活动指针；session-safety 24/24。

## 2026-12-11 真实会话清理与 ZCode 原生用量（未发布）

- 自建真实会话复现删除成功后输入历史残留：精确清理无外键的输入历史、侧栏分组成员和入组记录，沿用双库写锁与失败重试，保留其他会话及项目级输入。新增旧红新绿回归覆盖派生记录和事务回滚。
- 接通 ZCode 最终 provider usage 的 token 与请求计数，worker 仅传递必要数值字段，worker/reviewer 共享解析；费用和缺失回执保持 unknown。真实 production headless worker 的账本与原生回执逐项一致。
- 已直接操作本地安装面板取得展开/收起证据，真实模型受控长任务、暂停、强杀恢复与资源采样通过；锁屏后的侧栏删除、等待计数与退出刷新仍待同一 GUI 验证。Claude 模型问题暂搁置，正式发布按用户决定暂不做。

## 2026-12-10 KeyDrop 真实 provider 验收边界

- Codex 真实 production loop 的 worker/repair native usage 与自动账本逐项一致；ZCode、Pi（私有 OpenCode-compatible provider）和 dsh 的 provider recovery 均取得原 session ID 连续的真实证据。
- Claude 真实 401→等待阶段已观察到，但恢复未取得 assistant 完成回执；独立 TUI 证据显示模型未识别及 503，不能确认该 503 来自自动恢复请求。协议启动或 native HTTP 200 不代表 Claude 工具闭环。
- G01 dsh 投影/成员关系、G05 前台桌面交互、G07 真实模型长时资源曲线及 G04 正式签名/公开发布仍属于独立未验收边界。

## 2026-12-10 Codex/Pi 首轮延迟创建日志（未发布）

- Pi 恢复事件兼容当前原生日志目录与旧布局，仍核对精确会话和项目、拒绝目录越界；无 native relay 的旧 Codex 保持原有投递与用量路径。
- 修复原生 TUI 退出写满 PTY 后阻塞 provider 替换与退出回收：在原有 0.15 秒 TERM 宽限和 3 秒有界回收期间持续读取自有 PTY，保留最终进程组 KILL。新增 256 KB 退出输出的替换/关停回归；真实 Pi 的 401→等待→有效配置→原 ID 成功回合已验收（私有 OpenCode-compatible 配置）。
- 修复上一轮 readiness 保护导致的新会话首条任务无法发送：Codex 在收到首条消息后才创建日志，runner 却提前等待文件存在。现在等待精确原生 thread binding，允许明确 `thread/start` 的新会话为该路径预留一次首轮请求。
- Pi 同类问题也已修复：Keeper 自动分配新 ID 时，首次日志尚未创建也能记下该 ID，完成后只接纳该项目、该会话的首轮真实回执；显式/恢复 ID 缺少日志时仍记 unknown。
- 文件创建后校验主会话 ID、项目与原生用量；已有/恢复会话继续要求日志归属校验。同一路径在失败、并发或崩溃恢复后不能重复取得初始零基线，预算拒绝也不会消耗首次资格。
- 回归覆盖真实惰性创建时序、日志先于预留创建、错误会话/项目/子代理元数据、重复预留、恢复日志缺失与 Bash 3.2 空数组兼容。真实 Pi worker/repair 的 128/134 和 197/610 token 与账本一致（使用私有 OpenCode-compatible 配置）；默认 Pi provider 和当前连接被拒的 Codex provider 不因此验收。最终 full 由既有 pre-commit 执行，证据见执行计划。

## 2026-12-09 Codex 首回合原生用量计量（未发布）

- 真实 production-loop 证据显示：loop 早于 TUI/session binding 启动，首个自动请求在无法取得精确 rollout 时已建立 usage 预留，最终只能如实记为 unknown；后续已绑定回合可精确计量。
- 受管 Codex loop 现在在发送首个任务前等待当前 pane 的精确 thread/session-file binding（默认最多 30 秒，可配置 0–300 秒）；超时不预留、不发送。未受管 legacy pane 与显式调试 rollout 保持原路径。
- 新增两个先红后绿回归：延迟 binding 后只记本轮增量、binding 超时不发请求；`tui-usage` 13/13，相关 startup/loop-daily/codex-watch/docs 套件通过。最新 full `/private/tmp/ck-closure-full-20261209-codex-first-usage-readiness.json` 为 64/64、exit 0，保留隔离 HOME 安装态两项 SKIP。


## 2026-12-09 TUI supervisor 有界退出（未发布）

- 真实 Pi 退出时曾停留在 Darwin 内核退出状态，Keeper 的阻塞 `waitpid` 使 supervisor 长时间残留。改为 SIGTERM/SIGKILL 后最多等待 3 秒的非阻塞回收，超时如实报错；helper/child 清理报错也继续关闭 PTY、恢复终端与信号处理器，并删除本代 provider 状态。
- 新增旧红新绿回归，覆盖内核不返回子进程退出、stop 抛错仍清理 provider event/control，以及原有正常退出和 replacement 失败清理。

## 2026-12-09 Codex provider backend 热刷新（未发布）

- 修复 Codex 原生 app-server 在 provider 配置变更后仍缓存旧端点的问题：自动续接在所有 pane、输入、halt、配置和会话归属检查通过后，关闭 Keeper 自有 relay/app-server，创建新的私有 backend，再以原 thread ID 发送 `continue`；不重启或杀共享/外部 daemon。
- replacement 启动失败时回收旧 helper、失败 helper、Unix socket 和 binding attempt，不启动连接旧 backend 的陈旧 TUI；旧 attempt 不能使新 attempt 失效。
- 新增 transport 与 supervisor 回归：旧实现先红（transport 缺少 restart；监督器仍观测旧 backend），修复后 session-binding 26/26、provider-supervisor 46/46 通过。
- 真实 Codex HTTP 401→恢复验收 `/private/tmp/ck-real-codex-two-pane-20261209-kiji4756/report.json`：等待 provider、配置指纹变更、真实恢复回合、原 thread ID/selector、用户配置未改和 cleanup 全部通过。

## 2026-12-09 Codex 原会话恢复参数（未发布）

- 修复原生 relay 将新建会话的显式 sandbox/approval 参数带到远程 resume，导致 Codex 在读取原会话前退出的问题；恢复沿用原 thread 权限，model、provider、目录与原 ID 保留，新建会话仍保留显式权限参数。
- 回归覆盖分离/内联/短参数、自动权限模式、选项值及 `--` 后原样提示；旧实现 13 个分支失败，修复后 session-binding 24/24 通过。

## 2026-12-09 Codex 原生 Unix 入口兼容（未发布）

- 兼容 Codex 将所选 Unix 入口发布为 socket 符号链接的行为；仅解析该明确入口并固定实际 socket，普通文件与断链继续拒绝，关闭 relay 不删除外部入口或 socket。
- `session-binding` 新增真实监听/转发及外部入口保留回归；旧实现失败，修复后通过。四套相邻审计共 89 项通过，真实 Codex 本地 relay 启动及退出也已验证。

## 2026-12-09 Codex 审查证据读取（未发布）

- 修复独立审查提示同时要求读取快照文件又禁止所有命令的冲突；Codex/auto 在只读沙箱中可用本地只读命令检查明确候选证据，继续禁止执行项目代码、测试、gate、构建、网络、写入和委托。ZCode 保持原生 Read/Glob/Grep 与 Bash 禁用。
- 新增回归覆盖 Codex 和 auto 的证据读取许可、执行/写入边界及只读沙箱；真实旧实现已返回“文件读取需要命令，无法验收”的 `BUGS: 1`，修复前回归两分支失败。

## 2026-12-09 Runner 崩溃后的进程登记清理（未发布）

- `ck-review-process.py` 在确认 runner owner 消失后，先删除该 supervisor 自己的精确登记，再终止自有进程组；登记目录仅在为空时删除，避免强杀 runner 后留下 `.review-groups.*`。
- `burn-runtime` 回归覆盖 runner SIGKILL 后 worker 与登记同时清理，以及同目录另一 live owner 的进程和登记字节不变；旧实现两条失败，修复后两条通过。

## 2026-12-07 版本化源码制品（未发布）

- 新增 `packaging/release.py`：从当前源码树生成含版本/revision/树摘要及逐文件清单的自包含 archive；校验压缩包摘要、manifest、文件模式和安全路径。
- 隔离安装保存不可变版本目录与安装历史；支持升级、回滚及升级失败后恢复旧版本，默认不触碰桌面、tmux 或 launchd。
- 新增 `release-audit` 回归，覆盖完整性篡改、路径穿越、干净安装、升级/回滚、安装失败恢复和 Keeper 状态保留。真实正式 HOME、GUI、launchd、签名和公开发布仍未验收。

## 2026-12-07 Pane 会话归属与审计确定性（未发布）

- Codex/Claude/Pi 已提供 pane 身份但无打开文件证据时，不再把项目目录唯一的历史会话绑定给当前 pane；空 pane PID 不触发目录回退，只有调用方未提供 pane 时才允许唯一项目查询。
- 回归覆盖无证据 pane、空身份和多主会话；provider fake-TUI 持有自己的会话文件，确保 watcher 测试具备进程打开文件证据。loop/daily 审计显式禁用运行时段，避免机器时间使目标路径未执行。

## 2026-12-07 安全安装收敛（未发布）

- `install.sh` 新增 `--no-desktop`，可在菜单栏应用仍运行时更新 CLI 入口而不调用 Swift 编译器或覆盖现有桌面二进制；可与 `--with-tmux` 组合，未知参数明确拒绝。
- 隔离安装回归先证明旧实现仍会调用 Swift 构建，再验证桌面文件字节不变、编译器未启动且 CLI helper 仍正确链接。

## 2026-12-06 原生终端验收（未发布）

- 原生启动冒烟改为等待可用输入/认证界面，修复加载标题提前结束等待、attach 退出仍报成功、异常启动遗漏整体清理和 daemon 清理失败被忽略的问题。
- 从允许列表构建私有 HOME/XDG 环境，不继承 provider 凭证；分片终端查询可正确响应，取消也保存结构化结果，清理与复查错误不能伪装为成功。
- 新增可选未提交双行草稿与 detach/reattach 验证，显式包裹粘贴协议并保留原样 LF，不发送 Enter；detach 持续读取尾部输出，重复取消也完成有时限的清理。提供显式本地 provider 夹具及零模型请求守卫；离线假 CLI/PTY 回归自动接入 full。真实模型、GUI 和长时验收仍独立记录，见 [原生验收计划](docs/plans/2026-12-06-native-tty-closure.md)。

## 2026-12-06 会话安全与调度（未发布）

- 停止按标题/年龄回收会话，probe/review 共享明确 root ID 的清理请求；CLI 返回 ID 后记录进程归属，运行中不删，异常结束后可重试，worker 和未知历史保守保留。
- 共享清理启用外键级联，双库预先获取写锁；缺库、锁定和 schema 错误不再吞掉，失败请求原子保存并支持幂等对账。
- daily 共用主会话元数据规则，排除子代理及多主会话歧义；冷启动续接明确 ID，等待中会话选择变化则不投喂。
- TUI 选择优先使用目标 pane 进程文件证据，Claude/Pi/OpenCode 不再按最新时间挑选同目录多个候选；Codex 目录回退先拒绝歧义，再应用年龄窗口。daemon/SQLite 缺少精确身份时仍保守等待，未宣称完整自动绑定。
- OpenCode 改为在新受管 TUI 启动前分配 pane/generation 专属 session ID；watcher 不再用项目下唯一历史记录猜当前会话。错误事件必须匹配该 ID，且 SQLite 归属需通过核验；无 ID 的 `--continue` / `-c` 保留原会话但不触发自动恢复。
- 新增永久行为回归并替换错误的宽泛标题静态要求；修正商业化文档对 token、日志路径和已有面板能力的陈旧表述。验证及剩余实机/部署边界见 [收敛计划](docs/plans/2026-12-06-runtime-closure.md)。

## 2026-12-04 测试进程清理（未发布）

- 暂停恢复的状态/心跳矩阵使用真实非 Git leaf 流程，移除只有忽略文件的空仓库带来的非目标 Git 盘点；慢 Git 回归在旧夹具下耗尽 15 秒、调整后保留原预算及全部原断言通过。
- Git-backed 恢复测试明确核对真实产品文件的 baseline/candidate 清单和内容哈希，并增加 TUI review 暂停期间改源后拒收的回归，保留单次投喂、改动现场及未完成队列。
- loop-daily 审计的私有 shell 在超时或 SIGINT/SIGTERM 取消时清理整组子进程，覆盖启动窗口并恢复原信号处理器，避免遗留进程干扰后续测试。
- 增加旧实现失败的真实子进程回归，验证无关进程存活、重复取消与进程检查失败的边界；保留原 15 秒预算和失败退出语义。

## 2026-12-02 新手引导燃料（未发布）

- 新增 `guided-onboarding`，检查安装配置完成后核心操作的分步引导；强化 `onboarding`，从干净环境验收首次安装、配置、成功结果和常见错误恢复。
- 通用、领域与项目自定义燃料共享新手体验约定：围绕现有用户流程补足有证据的操作步骤、预期反馈和安全恢复路径，按实际入口验证，避免重复教程或凭空增加 UI。
- 回归覆盖显式筛选、方向保留与完成、自定义同名覆盖及引导任务入队；同步 45 类通用燃料与 90 回合空转阈值说明。
- 修复 Swift 测试门禁成功后遗留计时子进程、使捕获输出等待至超时的问题；回归验证 probe 和完整检查及时返回且无残留计时进程，保留原超时与编译失败语义。

## 2026-11-23 提交前复审（未发布）

- CI 证据收集按文件类型过滤 socket、FIFO 与符号链接，修复离线测试通过后复制 tmux socket 导致整条 CI 失败；新增直接执行 workflow 收集命令的回归，并明确 56 项为汇总检查数。
- GitHub Actions 切换到 macOS 15；macOS 14 镜像退役导致任务在执行测试前被平台取消，新增已退役镜像标签回归保护。
- dsh 配置恢复读取全局补丁与重复 CLI overlay，按 bundle、profile、全局、CLI 顺序核对最终选择；无 profile patch 时仍读取 bundle，禁用或动态配置保留人工处理。
- Pi 按原生优先级读取生效凭证，解析密钥与请求头的环境引用和转义；不再漏读凭证轮换，也不会因被遮蔽密钥改变误触发恢复。
- TUI 在 gate/review 暂停恢复时重新解析当前完成证据，拒绝等长替换后的旧成功缓存；恢复时同步运行阶段和状态心跳。
- headless gate、review 与修复回合在时段/交互暂停后保留阶段、已用预算和审查计数；修复 worker 失败使用 turn 预算，gate 复检失败使用 gate 预算，避免重复投喂和越界验收。
- watchdog 的临时目录过滤覆盖告警入口；进程测试严格检查退出与清理，避免遗留独立 runner 或把 `ps` 失败当作进程已退出。
- 新增配置失败回归与 dsh 原会话恢复集成用例；复审、完整提交门禁及推送安排见 [执行计划](docs/plans/2026-11-23-final-review-push.md)。

## 2026-11-20 实机验收收敛（未发布）

- OpenCode watcher 识别紧随当前 assistant 的成功或失败 idle 记录，保留最终答复、provider 错误及原事件身份，避免完成和配置恢复被漏读。
- TUI loop 同步限定当前回合：新用户输入、未完成 assistant、取消或不一致的 idle 不得复用上一回合完成结果；补充真实 SQLite 形态的回归。
- 本机安装、进程组迁移、桌面与有界在线复验结果见 [收敛计划](docs/plans/2026-11-20-release-convergence.md)。

## 2026-11-20 并行源码审计修复（未发布）

- 验收日志读写都拒绝 FIFO、符号链接和其他非普通文件，避免无限阻塞或误信外部回执；失败保留待恢复事务和未完成队列。
- 看门狗复燃的 runner 使用独立会话与进程组，不继承锁描述符；回归验证看门狗进程组终止后 runner 仍继续心跳。
- ZCode 配额生效时间支持七天内的跨年日期；非法时区保留 quota 分类、不发布猜测的恢复时间。
- TUI gate 被时段或人工策略中断后保留 gate 阶段，不再等待已消费的完成事件；review 中断保留审查预算与零缺陷计数，不误报解析失败。gate/review 等待不计入 worker 无进展超时。
- gate 脚本自身退出 125/126 时按普通失败计入重试预算，保留原始退出码日志；只有控制器中断或证据错误使用对应内部状态。TUI 在 gate/review 阶段丢失完成证据时明确停炉并保留任务。
- 私有 tmux 回归在删除临时项目之前等待独立 watcher 进程组退出，覆盖父进程退出后继续写状态的子进程，消除清理阶段的目录重建竞态。
- 各缺陷均补修复前失败回归，验证进度及部署边界见 [执行计划](docs/plans/2026-11-20-parallel-bug-audit.md)。

## 2026-11-20 门禁重试、看门狗归属与监督回归（未发布）

- headless 审查修复后的普通 gate 失败进入有界修复；`CODEXC_GATE_RETRIES=0` 时直接保留任务并停炉，不额外调用 worker。
- 候选变化或证据保存失败返回 126 时，无论首次复检还是修复后复检都立即停炉，避免将证据失效当作可重试测试失败。
- 补充零预算、两处证据失败及 quota、transient、BLOCKED、人工取消回归；过程与完整验证见 [执行计划](docs/plans/2026-11-20-post-review-gate-boundaries.md)。
- provider-supervisor 审计等待子进程明确报告信号处理器就绪，替代固定 0.1 秒等待；补充慢启动与真实进程退出断言，避免把已退出的子进程误报为残留。
- watchdog 忽略无法取得或非绝对路径的 runner cwd，避免 `cd ""` 沿用巡逻目录并误判炉子存活、跳过复燃；回归覆盖空结果、缺 cwd 字段、相对路径及后续有效 runner。

## 2026-11-19 Provider 等待计时修复（未发布）

- TUI 等待有效 provider 配置变更时，暂停经过归属与心跳核验的回合计时；恢复后沿用剩余预算，避免等待超过一小时即错误停炉。
- 恢复后状态重新显示执行中；等待计时不跨新任务，失效 supervisor、人工暂停和原超时保护继续生效。
- 新增确定性时间线和私有 tmux 回归，验证长等待后原任务只验收一次、重复暂停、剩余预算及失效状态；验证进度见 [执行计划](docs/plans/2026-11-19-provider-wait-timeout.md)。

## 2026-11-19 运行与验收边界修复（未发布）

- headless gate 修复回合为未分类失败增加有界退避重试，并单独处理 auth、quota、transient 和 BLOCKED；保留任务，修复成功后仍须重新通过 gate。
- 项目登记、watchdog 巡逻和桌面过滤统一排除 macOS 系统临时目录，避免缩窄 TMPDIR 后测试项目混入实际项目列表。
- ck-init-furnace 的 Python gate 直接运行 pytest；收集错误、零测试和测试失败均阻止验收。已有 gate 保留，旧模板需按 [运行手册](docs/OPERATIONS.md) 迁移。

## 2026-11-16 Provider 配置切换恢复（未发布）

- 四种 TUI 在 provider 故障与有效配置变更后，于同一终端续接确切原会话；共享指纹、生命周期监督和工具原生续接，保护草稿、归属、旧事件及重试预算。
- ZCode/dsh headless 在共享 turn 等待新配置，保留任务、session 与验收阶段；配额等待可绑定旧 provider，手动 halt、运行窗口与交互优先。
- 新增 provider 配置、supervisor 与 headless 回归及 [运维说明](docs/PROVIDER-RECOVERY.md)。验证结果见 [执行计划](docs/plans/2026-11-16-provider-recovery.md)。

## 2026-11-16 Codex 自动续跑修复（未发布）

- 修复同目录子 Agent 更新日志后抢占 watcher/loop 的主会话发现，导致主回合 429 被漏读、子 Agent 完成误显示为主任务完成。
- watcher 的进程文件路径与目录回退、loop 共用主会话筛选，同时核验物理项目归属并排除 `session_meta.source.subagent`；新增绑定日志。
- 新增 codex-watch 回归，覆盖主回合 429 自动发送、历史不重放、子会话/跨项目/坏文件隔离、配额禁重试和重试上限。验证记录见 [执行计划](docs/plans/2026-11-16-codex-subagent-watcher.md)。

## 2026-11-15 Harness 与文档体系（未发布）

- audit 改为自动发现 `tests/*-audit.py`，新增失败注入锁定“新增回归漏跑但全绿”的缺口。
- 统一入口增加 quick/full、套件选择、JSON 清单、原子结果报告、显式保留日志与严格 SKIP 模式；报告核对预计检查并记录清理结果。
- pre-commit 按仓库规则运行完整离线门禁，新增 macOS CI 与产物上传。
- 通知对等回归注入固定时钟，避免高负载跨过 3 秒回退间隔导致偶发误报，补 2/3 秒边界断言。
- 新增文档总览、Harness 合同、贡献指南、状态恢复、发布与执行计划；docs 阶段校验本地链接、导航和完整提交门禁。
- 校正独立上下文不等于跨模型、成功日志默认回收与离线/人工验证边界。详细验证见 [执行记录](docs/plans/2026-11-15-harness-docs.md)。

## 2026-11-07 今日变更复审

- 修复夜间接管输入框边框正则误接受字母 s，保留带外围空格的真实边框。
- 夜间 gate 检查改为非阻塞、普通文件校验及 2 MiB 限制，防止 FIFO 或超大文件阻塞监视器。
- 夜间接管新增两项失败复现及回归，共十项；补全自动确认工具矩阵、模式差异和接管时段语义。

## 2026-11-06 全工具复审

- 审计范围明确包含 Codex、Claude Code、Pi、OpenCode、ZCode、dsh；工具矩阵标注离线覆盖与在线验证边界。
- OpenCode 两处 SQLite 只读连接改用转义后的文件 URI，修复数据路径包含 ?/# 时静默丢失会话和完成结果。
- ZCode 主会话及 retry 文件改为非阻塞读取并检查普通文件，修复 FIFO 导致无限等待。
- dsh 使用 --json 的本进程 session/final 事件取代最新目录猜测，原子保存会话、保留失败/超时续接、检查目录/身份并隔离工具文本；认证、配额和网络失败分类并保留退出码。新增 dsh-session 专用回归及安装 helper。

## 2026-11-06 队列性能与状态读取优化

- 移除队列调度、入队扫描和离线审计逐任务复制后续行列表的开销，长队列扫描不再因该复制呈平方增长。
- ck status 非阻塞打开并验证普通文件，限制状态/注册表为 1 MiB、PID 为 32 字节；journal 只读取最后 1 MiB，避免 FIFO 挂起和历史记录无限读取。
- 修复状态基准脚本缺少 CK_COMMON_DIR，按被测版本解析共享 helper；新增 status-audit 回归并纳入完整入口。

## 2026-11-06 任务合同与验收边界复审

- 保留多行队列任务中的代码缩进和段落空行；重复入队按完整合同去重。
- 入队忽略已有任务合同内的代码围栏，发布前确认新任务可被 ready 解析器读回，避免报告成功但任务落到 done 后。
- 离线 leaves 审计不把嵌套验收复选框计作独立任务，代码围栏闭合规则与运行时一致。
- 离线审计读取 queue/gate 前以非阻塞描述符验证普通文件类型，防止 FIFO 无限挂起。
- 验收快照拒绝空子模块误解析为父仓库；显式检查隐藏的未跟踪文件与脏嵌套子模块。
- ZCode worker 和独立审查器只采纳最终结果事件中的回答，子工具输出不能覆盖完成或审查结论。

## 2026-11-06 ZCode 空会话与续接修复

- 修正误用 OpenCode `ses_` 前缀的 ZCode 会话校验，按真实 CLI 的 `sess_` 格式保存与续接；损坏的本地 ID 在调用 CLI 前阻断。
- 使用 stream-json 的 turn.started 提前保存重试会话，首次失败、空响应、配额通知和超时后沿用原会话；有效上下文与待重试上下文分开保存。
- 最终回答仍须成功退出；拒绝续接 ID 突变，子工具事件不替换 worker 会话，保持原有配额分类与输出限制。
- 新增 zcode-session 离线回归；本机 173 个已确认属于 CodingKeeper 的无产出失败会话经完整数据库备份后采用 ZCode 原生软删除，保留当前续接会话及所有内容。

## 2026-11-06 燃炉审计与工程 Prompt 燃料

- 默认全天运行；修复看门狗拒绝无时间窗复燃、复燃丢失显式时段和时区。
- 内置十类工程 Prompt，项目级追加、持久化轮换、并发安全入队；ZCode 默认持续 burn，完整两遍无产出后在线等待新料，动态加料自动恢复。
- worker/gate/reviewer 共享受管进程组及 owner 监护，正常退出和强制终止后不留下组内后台进程。
- 自动入口默认要求真实 gate；验收取得事务锁后再次校验候选；队列解析正确处理代码围栏和嵌套验收标题，各状态计数统一。
- 验收新任务重置空转计数，避免新加料后提前熄火；headless 保存 worker Prompt 与输出证据。
- 默认审查仅认 CLI 最终回答，拒绝陈旧 BUGS: 0；自测失败返回非零，入队保护未迁移旧队列。
- 新增 burn-runtime / prompts 回归，更新原时段测试及操作文档。详见 [审计报告](docs/AUDIT-2026-11-06.md)。

## 2026-11-05 ZCode 套餐时段修复

- ZCode 自动任务默认限定 UTC+8 的 23:00–次日09:00，覆盖 worker、门禁、独立审查和 watchdog 复燃。
- 配额等待持久化到下次开放，修复套餐未生效通知被当普通失败反复请求；截止和人工暂停停止受管子进程。
- 等待/退避不再显示正在执行；桌面防止重复实例。

## v2.1.0 (unreleased)

2026-11-05 深度审计加固（[完整报告](docs/AUDIT-2026-11-05.md)）：
- 修复启动 watcher 阻塞、配置损坏、工具/参数/会话归属与 tmux 环境传播；配置编辑要求 Python 3.11+。
- worker/reviewer 退出码与协议双校验，修复后 gate 强制通过；每次投喂的新鲜度水位防止旧 DONE 被误验收。
- 跨车道原子锁、owner 清理、有效恢复预算、人工 halt 保护；补齐三工具 watcher。
- ZCode 输出文件解析及接力校验，安全安装路径，桌面有界后台读取与极端时间戳保护。
- `ck status` 单进程聚合：本机 100 项目离线基准中位 11.37s → 0.16s。
- 新增离线行为回归和独立 HOME/tmux 全套测试环境，keys 不再发送模型请求。

悬浮条任务面板 + 监督链路自愈（v2.0 的显示与监督体系全面落地）:
- 悬浮条任务面板: 空闲 3px 细线 / 悬停弹出状态计数 (品牌 logo + 转圈运行数 +
  暂停待处理数) / 新任务蓝闪·完成绿闪 4s (10s 去重) / ⛔⏸ 琥珀常驻警示 /
  点击展开自适应任务卡片 (状态色点 + 时长 + 完成时刻, 封顶半屏滚动)
- 生命周期: 会话退出自动收线 (心跳过期语义), 闲置会话持续等待不自弃
- 监督自愈: attach 补挂 watcher、rollout 发现 cwd 匹配 fallback (适配新版
  codex 日期子目录)、逐会话判活、回扫无窗口上限
- codexc 交互默认化: 默认纯交互不自动投喂, 无人值守显式 `codexc loop`
- 通知: 完成绿闪+系统通知、不可续跑错误常驻警示 (stderr 尾带回), 全局弹窗
  间隔总闸 (CODEXC_NOTIFY_GAP)
- 治理: 集成测试 /tmp 世界不再污染项目注册表; 交互会话注册补齐
- 无人值守韧性: 瞬时 park 有界自愈 (10/20/30/40min 退避, CODEXC_AUTO_RESUME) +
  worker 错误分类决策 + 回合心跳 + runner cwd 扫描锁 (双开竞态根治, 配合 tmux 脱管承载)
  worker 错误分类 (auth 即停/quota 等重置/transient 退避) + 回合心跳保活面板
- 产品命名入口: `zcodec`/`dshc` — 与 codexc 家族同构 (裸命令 = 非自动:
  zcodec 唤起 ZCode 应用 / dshc 打印说明, 绝不自动跑; `run` = 夜间 runner;
  其余保留动词或 CLI 参数透传), 补齐 `*c` 命名家族统一
- 诊断: zcode worker 失败带回 stderr 尾; 门禁加 swift -typecheck
- 修复: 投喂消息进程级单行化 (剥离 CR/LF) — 尾随换行被 send-keys -l 字面
  打进 composer 会被 TUI 当作换行而非提交 ("continue 已输入未发送");
  watcher 启动记录消息逐字节形态, 此类事故可直接对账

## v2.0.0 (unreleased)
多工具运行时（CodingKeeper 首个完整版）:
- 工具适配: claude / pi / opencode (TUI), zcode / dsh (headless), 六工具矩阵
- codexc-headless: headless 夜间通道（队列/gate/审查/burn 与 TUI 管线同语义）
- burn 模式（默认开）: 队列空闲自动投喂持续改进指令, 十维收尾审查
- 熄火保护: 连续空转自动停炉通知
- c 家族命令面: claudec / opencodec / pic / zcodec / dshc
- codexc fuel: 四工具燃料表（cc-switch 数据源）
- 可靠性: 新鲜度令牌(防陈旧误收)、runner 锁、kill_tree、双路径信任预种、
  符号链接/CJK 会话名、容量错误续命(rollout 尾检测)
- 测试: 4 工具×13 集成场景 + 7 故障注入 + headless 4 场景 + 一致性矩阵
- 文档: HANDLING.md 处理逻辑手册 + docs/ 体系

## v1.0.0
- 按目录 tmux 会话 + 429 自动续命 watcher + codexc-daily 每日恢复

### Leaf audit hardening (2026-11-05)

- ZCode defaults to queue-only execution and requires a configured gate.
- Capture exact leaf baseline/candidate evidence, detect verification mutation, and recover queue/journal acceptance transactions.
- Preserve reviewer failure/final-output semantics; add offline `ck leaves` audits and complete multiline task contracts.
- Reconcile project leaf queues and the 95-check candidate catalog with source evidence.
