# 2026-11-26 全源码审计

状态：已完成。只读审计；未修改产品运行逻辑。

## 目标与范围

审视 CodingKeeper 当前源码中的可复现缺陷、性能与 token 成本、状态/部署隐患、
测试盲点，以及产品功能是否仍服务于编码 Agent 无人值守运行时这一核心目标。

## 步骤

1. 核对仓库身份、工作区、贡献约束、架构/状态契约和近期审计记录。
2. 并行只读检查 runner/provider 生命周期、持久化/测试 harness、fuel/token/产品方向。
3. 主审检查 CLI、调度与集成边界，交叉核对源码、回归和历史结论。
4. 跑当前完整离线测试基线；把通过与跳过范围同源码审查发现分开报告。
5. 汇总按严重度排序的发现，标注代码证据、触发条件、影响、置信度和建议优先级。

## 验证与边界

- 仓库：`/Users/wardonguo/Documents/work/code/AI/AIworkspace/codingKeeper`
- origin：`https://github.com/g8cc/codingkeeper.git`
- 开始时 Git 工作树干净，HEAD 为 `df5ff8a`。
- 测试基线：HEAD df5ff8a9dc8743bc2c333400a34b3031aa09ee7d；
  tests/run-all --profile full 退出 0，56/56 检查齐全：53 pass、2 pass_with_skips、
  1 keys inventory report，清理完成。
- SKIP：Swift trivial probe 超时/工具链问题，Swift 层未覆盖；watchdog-deploy 的两个
  实装检查在隔离 HOME 下跳过。真模型、GUI 点击、在线 provider 和部署未验收。
- 两项 P2（halt 竞态、伪造 pending）在 /private/tmp 隔离世界动态复现；仓库源码未改。
- 当前仅新增本审计计划及其导航链接；用户原有修改无，审计开始时工作树干净。
- 不执行真实模型调用、桌面点击、生产会话清理或部署。

## 当前发现

以下是源码审阅、隔离复现和当前完整离线套件所得。

### P1：伪造 pending 可绕过验收并写出证据目录

ck-leaf.py:401-458 的恢复逻辑把任何可解析的 acceptance.pending.json 当成已授权事务；
它按文件提供的 before/after/line 更新队列和 journal，并按文件提供的 directory
写 accepted.json。ck-leaf.py:191 将 .codingkeeper/ 排除于 worker 候选快照，因此这类
工作区状态编辑不会被源码指纹发现。恢复入口会在 codexc-loop:523 和
codexc-headless:661 启动时执行。

隔离临时项目的动态复现中，伪造 pending 后执行 python3 ck-leaf.py recover 退出 0，
把 ready 项改成 checked、追加 forged | accepted without review，并在 evidence 目录外
创建 receipt。当前测试验证崩溃恢复和符号链接边界，没有验证伪造事务拒收。

触发前提是 worker 对项目内 .codingkeeper/ 有写权限；当前 TUI/headless worker 与控制器共享
项目工作区，且状态目录位于其中。影响：可跳过任务 gate/review 的验收授权，并制造虚假 journal/receipt；
路径字段还能把 receipt 写到任意目录。需将恢复记录绑定到无法由 worker 改写的授权证据，
校验事务 schema、ID、evidence 路径与候选指纹，拒绝目录外写入，并增加伪造状态回归。

### P2：人工 halt 与验收没有共同的线性化点

ck-leaf.py:484-495 在拿到验收锁后先检查 halt（487），随后读取队列和扫描候选（491），
再写 pending（493）；ck-leaf.py:514-527 创建 halt 时不拿同一把锁。

隔离竞态复现将 halt 写入安排在验收锁内的第二次候选快照期间；程序仍退出成功、勾选任务
并创建 receipt，且 halt 文件继续存在。影响：用户已请求停炉后，正在收尾的验收仍可提交。
建议把停炉与验收提交序列化，并明确谁先发生的边界；增加同步故障注入回归。

### P2：TUI 追踪只绑定项目目录，不绑定 pane 会话

codexc-loop:184-219,253-260 与 ck-watcher.py:15-64 以 cwd 选最新会话/rollout；
codexc-loop:473-485 在投喂时记录该候选，后续 :719-723 只检测投喂后的路径变化。
同一项目同时有多个主会话时，选择器可能跟踪另一会话；另一个会话的活动可能令当前任务
停滞、误读完成或停炉。已有 Codex 回归覆盖子代理和其他项目，没有覆盖同 cwd 的多主会话；
此项为源码级中高置信度风险，尚未动态复现。

### P2：空队列默认扫描消耗可观，且没有每项目硬预算

TUI/headless 的 CODEXC_LOOP_IDLE 默认开启（codexc-loop:107-112、
codexc-headless:83-89）；空队列依次调用燃料提示。默认通用目录 44 项，
CODEXC_IDLE_PARK=2 将无改动上限设为目录数的两倍（ck-common.sh:278-290），
即连续两遍目录、最多 88 次 no-op 模型回合后才进入等待；每轮 no-op 都要等模型返回并由源码
快照确认（codexc-headless:682-722,776-792）。燃料耗尽后默认每小时重新开放扫描
（ck-prompts.py:317-357、docs/FUEL.md:44-47）。

另一个默认入口是普通 TUI：codexc:1083-1085 会启动 idle watcher，默认 600 秒后可接管；
ck-night-loop.py:114-141 在夜间确认空输入框和 gate 后启动循环。用户未显式运行 loop
也可能触发自动工作。实际费用取决于模型、上下文与响应长度，本轮没有真实计费数据。
建议让自动燃烧显式 opt-in，为项目设调用/token/金额预算，并缩短或跳过重复 no-op 扫描。

### P2：等待燃料时仍每 5 秒遍历 Git 文件元数据

两个 runner 默认 poll 为 5 秒（codexc-loop:47、codexc-headless:72）。耗尽标记存在时，
ck-prompts.py:334-347 的每次 available 都执行 source_revision()：运行
git ls-files 并对清单中的每个源文件 lstat（:299-314）；即使模型已等待，CPU 仍周期性消耗。
本机 189 个 Git 文件清单，source_revision() 连跑 5 次中位数为 0.1377 秒/次；
按 5 秒轮询约占每个等待项目 2.75% 单核等效墙钟时间；大仓库和多项目会放大。
建议将昂贵的源码变化探测单独降频/做事件化，队列新任务仍可快速响应。

### 产品/观测判断（不是已确认的正确性 bug）

- ck fuel 的实现（codexc:923-968）只查 codex/claude/pi/opencode 的 cc-switch relay 请求
  金额和请求数，没有 token 数或 project/fuel attribution；zcode/dsh 不在该接口范围。
  因此无法验证 88 次扫描的项目级成本，也无法执行成本上限。应先补跨工具的每回合成本/令牌
  记录，再按“成本 / 有源码改进 / 用户工单验收 / 人工介入”评估燃料价值。
- 默认通用燃料把 UX、商业转化/定价、产品发现与工程问题放入所有项目轮转；细分领域另有
  85 项。项目筛选功能存在，但默认自动扫描依旧可能把预算花在不适用方向。建议默认使用
  工程核心小集合或明确选择项目策略，商业方向仅由项目维护者启用。
- ck-morning.py 展示 receipt 数，ck-quality-trend.py 统计审查轮数/gate 重试；
  这些指标衡量控制器活动和门禁摩擦，不能代表用户价值。该限制已在
  docs/AUDIT-EXECUTION-QUALITY-2026-11-15.md 记录，本轮复核确认仍适用。
- codexc 帮助注释称 night takeover 窗口默认 00:00-08:00（74-76），
  ck-night-loop.py 实际回退默认 23:00-09:00（105,160-165）；若用户未设置覆盖值，
  实际行为比帮助早一小时开始、晚一小时结束。低严重度但涉及自动调用时段，需统一默认。
