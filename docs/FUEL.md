# 改进燃料与人机交接

**方向叫「改进燃料」，具体可验收的任务叫「改进工单」。** 内部验收单元仍使用 leaf，历史 `ck leaves` 和叶子 ID 继续兼容。`ck fuel` 查询的是供应商和 token 消耗；`ck prompts` 管理的是改进方向。

## 45 类通用燃料与 95 类领域燃料

内置可用目录共 140 类：45 类通用燃料，以及 19 个领域包中的 95 类领域燃料。默认只启用通用目录；领域包按项目已有能力组合。燃料提供寻找问题的方法，不代表每个项目必须做 140 项改动。每轮先确认实际能力、已有工作、用户收益、成本和验收，再完成一个完整结果。不存在界面、SDK 或商业入口的项目可以记录不适用，不能凭空补出一套产品。

| 方向 | 燃料 ID | 可以交付的结果示例 |
|---|---|---|
| 工程质量 | `correctness`、`reliability`、`security`、`edge-cases`、`test-coverage`、`performance`、`observability`、`dependencies`、`maintainability`、`documentation`、`data-integrity`、`compatibility`、`resource-lifecycle`、`concurrency`、`operability` | 修复可复现错误；恢复不丢状态；关键行为回归；有基线的性能优化；有效诊断与可运行说明 |
| 用户体验 | `onboarding`、`guided-onboarding`、`usability`、`accessibility`、`responsive`、`empty-states`、`error-recovery`、`search-discovery`、`data-portability`、`localization`、`user-feedback`、`user-control`、`supportability`、`information-architecture` | 首次使用成功；新手能按步骤完成核心操作；少一次重复输入；键盘可达；窄屏可操作；空状态有下一步；失败可重试；数据可备份恢复 |
| 产品能力 | `product-flow`、`integrations`、`api-experience`、`trust-privacy`、`activation`、`retention`、`collaboration`、`product-measurement`、`domain-fit` | 补齐现有核心流程；SDK 样例真正跑通；隐私说明与实现一致；更快获得第一项价值；再次使用能恢复工作 |
| 商业与交付 | `conversion`、`packaging-value`、`pricing-evidence`、`operating-cost`、`release-readiness`、`product-discovery`、`experiment-design` | 价值表达符合实际功能；可离线运行的演示；收费决策的证据；单位资源成本下降；本地安装包可用；实现明确的小需求 |

所有燃料要求真实依据和适当验证。收入、转化率、客户评价、用户访谈、合规认证必须有来源；没有来源时保留假设和验证办法。测试通过不能替代用户流程、设备或浏览器验收。所有通用、领域和项目自定义方向共用的新手体验约定是：任务涉及用户可见流程时，检查新手是否能从现有入口独立完成首个有用结果；若发现与任务相关的具体阻碍，补最小的分步操作、预期反馈和安全恢复路径，并用干净环境或本地模拟验证。纯后台改动、没有实际新手路径或缺少证据时注明不适用，不为凑任务新增 UI/教程或重复提示。`onboarding` 方向从干净环境端到端检查准备/安装、配置、首个目标、成功标志和常见错误恢复；`guided-onboarding` 方向检查安装配置完成后核心操作的分步引导。

## 一轮怎样选题和验收

首次初始化生成 `CK-FIRST-01`。它只读验证一条 README 中的首次使用路径，报告首个阻碍或成功证据。核对已有实现和待办后，最多推荐一张后续工单。已有队列不会被更换。

轮换 Prompt 要求最多比较三个有依据的候选，最多实施一项。已有实现优先补验，缺少差距可以停止。对使用流程报告用户能否完成目标，以及可复核的前后结果。两条执行通道都要求有改动的空闲回合单列 `证据:` 行，接受 Markdown 标签和中文冒号，拒绝空行和占位回显。无改动时以 `TASK_RESULT: DONE (idle)` 收尾。控制器检查格式、源码快照和门禁，审查员核实证据是否支持用户结果。

## 领域包怎样选择

领域包是「某个细分领域内通用」的检查方法。例如检索包检查摄入、相关性、引用、权限与更新；学习包检查进度、测验、练习、课程关系与学习者控制。全部 19 包的目录、适用条件与真实项目示例见 [FUEL-DOMAINS.md](FUEL-DOMAINS.md)。

Agent 阅读实际代码、产品约定、测试与已有任务后选择；Keeper 只校验、持久化并轮换。`domain-fit` 是默认通用燃料，允许 Agent 使用 `ck prompts enable` 匹配已有能力并记录证据；不能按项目名字猜测或为延长运行启用所有包。新增业务、定价或市场定位仍是人类决策。

```bash
ck prompts packs                        # 领域目录、适用条件与当前启用状态
ck prompts packs learning               # 查看一个包的五类方向
ck prompts list                         # 当前实际轮换目录
ck prompts list --all                    # 全部可用方向，含未启用领域
ck prompts show rag-citations            # 查看不依赖启用状态或筛选
ck prompts enable retrieval ai-agents    # 为当前项目持久化组合领域
ck prompts disable ai-agents
ck prompts packs --json
```

配置保存在 `.codingkeeper/fuel-packs.json`：`{"version":1,"enabled":["retrieval","ai-agents"]}`。启用/禁用在 acceptance.lock 内原子写入，保留已有附加字段和决策依据；重复启用不改写文件。它不会移动队列、解除暂停或启动 runner。无效版本、未知/重复 ID、FIFO 和符号链接会报错，避免静默使用错误配置。

`CODEXC_FUEL_PACKS=retrieval,ai-agents` 对当前进程覆盖持久化配置；显式空值关闭当前进程的所有领域包。`CODEXC_PROMPT_IDS` 优先指定最终方向与顺序，也能显式选择未启用领域中的已知 ID。`packs --json` 分别报告配置包和环境生效包；显式方向筛选仍以 `list` 为准。检查命令不修改启用状态。源码能力变化时应重新审查适用性。

### 只预览与本次问题有关的方向

遇到长任务中断、重复返工或用户在多个入口看到不同结果时，可从两个可选包各取一两条。以下命令只显示目录和提示词，保留当前项目配置、游标与暂停状态。

```bash
ck prompts packs agent-delivery
ck prompts packs product-journeys
CODEXC_PROMPT_IDS=delivery-session-handoff,delivery-review-rework,journey-entry-parity,journey-waiting-cost ck prompts list
ck prompts show delivery-session-handoff
```

在 CodingKeeper 中，跨会话续接可检查换会话后原工单是否真正送达，跨入口一致性可对照 `ck status` 与 `ck morning --project .` 对同一暂停的说明。详细验收示例见[领域目录](FUEL-DOMAINS.md)。两个包默认关闭，加入目录不会扩大已有项目的轮换范围。

## 夜间怎么持续工作

1. 优先执行 `queue.md` 的 `ready` 工单。
2. 默认工作日09:00–23:00不下发；其余时间允许，同项目人工交互优先。仅在设置 CODEXC_LOOP_IDLE=1 显式开启 burn 后，队列空时才轮换改进燃料，每轮选择一个适用、未被覆盖、可验证的问题。
3. 有源码变化的成果通过真实 gate 和独立审查后才记为已验收。headless 回合有改动却未提供证据时保留工作区、暂存内容与提交，停炉留待核对；不会重置 Git。
4. 连续两遍当前生效目录没有源码变化时进入 `waiting_fuel`（仅通用目录为 90 回合，启用检索包后为 100 回合），runner 保持在线且等待期间不请求模型。
5. 新 ready 工单立即执行；燃料/合同变化会重新开放扫描；Git 源码指纹默认每 60 秒复查一次，耗尽目录默认每 3600 秒重新开放。

`CODEXC_FUEL_RECHECK=1800` 把定时复查缩短为半小时；`0` 关闭定时复查，仍响应新工单、源码和燃料变化。等待燃料时，源码指纹默认每 60 秒复查一次，避免每个 5 秒轮询都遍历 Git 文件；`CODEXC_SOURCE_RECHECK=0` 可恢复每轮即时复查，或设置 1–604800 秒的项目级间隔。燃料目录和 ready 队列仍每轮检查。合法范围为 0–604800 秒。复查不清除人工暂停，也不绕过配额、时段、测试失败或独立审查。它保证系统能继续寻找有价值的工作，不保证没有需求差距的项目一定能产生八小时成果。

可以给不同项目选择不同方向：

```bash
# 默认使用通用方向，叠加项目已启用的领域包。
ck prompts list
ck prompts show onboarding

# 当前启动的 runner 仅轮换这些方向，顺序与配置一致。
CODEXC_PROMPT_IDS=product-flow,onboarding,error-recovery,conversion ck zcode run

# 补充项目特定燃料，或直接加入已确定的改进工单。
ck prompts add export-quality --file ./export-quality.md
ck enqueue --file ./verified-improvement.md
```

项目自定义燃料保存在 `.codingkeeper/prompts/`，可以覆盖同名内置方向；自定义文件上限为 128，活动/可用目录校验上限为 512；全部 140 类内置加 128 类自定义可同时工作。自定义同名领域方向在禁用该包后仍是项目燃料。容量校验独立于方向筛选并在锁内执行，并发加料不能越过最后一个位置。选择了 `CODEXC_PROMPT_IDS` 的 runner 只扫描该名单；新增方向需要加入名单才会参与轮换。

runner 使用 `next --reserve` 保留当前方向，工单绑定方向、令牌与实际 Prompt 摘要。轮次耗尽时可[更换会话续接](PROVIDER-RECOVERY.md)，不切换方向。锁内核对无改动后记录 `noop.json` 并关闭工单，不写验收回执。有改动时由验收事务推进游标。即使下次是同一方向或固定文本，也会重新取基线。额度失败、超时、投喂失败、时段截止、人工让位及进程退出均不消耗当前方向；重启后继续同一方向。完成令牌在锁内校验，重复完成幂等，错误令牌不改状态；普通 `next` 不绕过已保留方向。

燃料内容、合同、启用领域或方向顺序变化时，从新目录首项重开扫描并重置无产出计数；已有旧格式 `burn-cursor.json` 继续兼容。活动工单含未验收改动、已有候选或已尝试换会话时，无法安全切换目标会停下，先核对当前基线和工作区。修改发生在检查与取下一项之间时，变化会在随后检查中被确认，不会被耗尽标记吞掉。

## 人工交互让位

本轮按项目级让位：新版 `codexc` 的人工交互会话写入 `.codingkeeper/interactive/<token>.json`，绑定owner PID和出生标识。相同项目的worker/gate/review及watchdog让位，其他项目继续；用户会话结束后恢复等待的原任务。进程退出或PID被复用不会永久占住项目，多个会话各持有自己的token。无效或链接状态拒绝自动下发。

显式设置 CODEXC_NIGHT_IDLE=600 后，已知 TUI 连续空闲 600 秒的接管会释放该 owner 的人工阶段，并再次检查输入框与归属；默认值 0 表示关闭。窗口默认工作日夜间及周末。其他前端可通过 ck interaction begin --owner <会话PID> / ck interaction end <返回token> 接入；ck interaction check 只读核对。未接入的 ZCode/其他桌面原生会话不能仅凭应用开着判定有人正在操作，可用 ck pause [原因] 暂停，不能宣称自动检测已覆盖所有 GUI。

## 人类决策如何交接

AI 在已授权范围内完成可逆的实现、测试、样例与文档。定价、产品方向、生产权限、对外沟通和发布等选择写成决策工单，其他独立工作继续进行。实际阻塞整个当前工作的条件仍使用 `TASK_RESULT: BLOCKED`；不能把它伪装成成功。

```bash
ck propose --file ./decision.md
ck morning                    # 默认跨登记项目汇总最近 12 小时
ck morning --hours 8
ck morning --json
ck morning --project /path/to/project
```

`ck propose` 原子写入 `review-needed`，与验收共享锁，重复的相同提案不会反复入队；以稳定 `DECISION-XXX` 开头的待决策项，换一种文本也不能重复加入（ID 大小写不敏感，需要核对已有提案），未完成验收事务会阻止改写。它不移动 ready/done，也不改变暂停状态。决策稿应包含：稳定 ID、受影响用户和目标、当前证据、候选方案、推荐、收益、代价、风险及验收办法。

晨报只读取文件：列出有 receipt 的近期验收、待决策、待复核、待分类项及 ready 数量、暂停原因、已配置领域和状态陈旧/读取问题。配置领域不等于旧 runner 的实际环境；后者可被进程环境覆盖。状态时间允许整数/小数，超过 120 秒或提前超过 5 秒会明确显示陈旧。`DECISION-` ID 归入待决策，`CK-01`、`export-flow-002` 等带数字任务号的工单归入待复核，其余待分类。文本显示最近 20 条成果及每类前 20 项。JSON 的 `pending` 和 `pending_counts` 提供分类明细和计数，兼容字段 `decisions` 和 `decision_count` 仍覆盖所有未勾选的 `review-needed` 项；journal 仅尾读 1 MiB，更早记录仍保留在原文件。没有 receipt 的历史自述不会自动成为已验收成果。

## 长期运行的存储

工单关闭后，已验收证据和无改动记录默认各保留最近 50 份。`CODEXC_EVIDENCE_KEEP=N` 设置 0–10000；0 关闭保留清理。活动工单、pending 事务和未验收证据始终保留，journal 不裁剪。共享 blob 只有在没有任何证据硬链接引用时才回收；快照写入和清理共用验收锁。清理失败会诊断，不撤销已持久化验收。

快照的 16 MiB/文件与 128 MiB/快照限制约束内容 blob。超限内容仍流式计算哈希并记录大小、类型和模式；缺少 blob 的变化会明确省略文本 diff，审查须结合哈希与当前源码，不静默丢掉路径。

运行日志默认位于 `~/.codingkeeper/codexc-watch.log` 和 `codexc-daily.log`；`CODEXC_LOG_DIR` 可覆盖。若新日志尚不存在，首次写日志时原子迁移旧 Codex 日志；新旧同时存在时保留两份历史，后续写新位置。
