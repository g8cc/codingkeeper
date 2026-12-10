# 2026-12-06 源码复核与未完成工作盘点

状态：已完成（源码审计与验证完成；确认缺陷和能力缺口尚未修复）。基线：`789d033bf5848ce40fde5bdd73fe13b0728759a4`，日期：2026-12-06。

## 目标与范围

回答“当前还有哪些工作未完成”，按当前代码、历史计划、当前项目队列与可核对证据区分确认缺陷、能力缺口、实机验收和产品化候选。审阅重点是任务从启动、投喂、完成事件、候选快照、gate、独立审查到原子验收，以及恢复、清理、燃料、桌面和交付边界；不声称逐行形式化证明全部源码无缺陷。

开始时物理 cwd 为真实 `codingKeeper`，origin 为 `https://github.com/g8cc/codingkeeper.git`；`main` 工作区干净，HEAD 与本地 `origin/main` 一致。本轮只增加本记录与计划索引，不修改产品逻辑或回归测试，不提交、不安装或重启服务、不调用真实模型、不改写真实会话、项目队列或 halt。真实 ZCode 数据库仅以只读连接查看 schema，未读取会话内容或盘点生产孤儿数据。

已读 [贡献流程](../../CONTRIBUTING.md)、[排障手册](../triage-playbook.md)、[Harness 契约](../HARNESS.md)、[状态与恢复](../STATE-CONTRACTS.md)、[发布流程](../RELEASE.md)，以及最近交接计划。隔离复现直接调用原实现；它们是本轮审计证据，尚未变成仓库的永久回归。

## 审查步骤

- [x] 核对 cwd、origin、Git 状态，阅读贡献、排障、Harness 和状态/发布契约。
- [x] 审阅执行、验收、恢复、燃料、桌面、安装与测试的关键路径。
- [x] 对照最新计划、当前队列及同 SHA CI 归档，排除已经关闭的旧问题。
- [x] 私有 HOME/双 SQLite 复现误删、活链保护范围、级联缺失和失败静默；验证多会话选择器及 daily 子会话干扰。
- [x] 当前真实 HOME 安装审计补验，记录覆盖与边界。
- [x] 当前 full 完成并核对全部检查、SKIP、退出码和清理结果。
- [x] 最终文档、链接导航、Git diff 和工作区改动核对。

## 当前实现已经形成的闭环

| 模块 | 当前实现与审阅入口 | 判断 |
|---|---|---|
| 统一入口与工具适配 | [ck](../../ck)、[codexc](../../codexc)、[zcodec](../../zcodec)、[dshc](../../dshc)；4 个 TUI 工具和 2 个 headless 工具 | 主通道已实现，旧 `codexc` 是兼容入口 |
| 任务执行 | [codexc-loop](../../codexc-loop)、[codexc-headless](../../codexc-headless)、[ck-common.sh](../../ck-common.sh) | ready 投喂、回合新鲜度、失败分类、gate 修复和审查收敛均有实现 |
| 验收与持久化 | [ck-leaf.py](../../ck-leaf.py) | 基线/候选清单、指纹复核、事务恢复、queue/journal/receipt 关联及证据保留均已实现 |
| 会话与 provider 恢复 | [ck-provider.py](../../ck-provider.py)、[ck-tool-supervisor.py](../../ck-tool-supervisor.py)、[ck-watcher.py](../../ck-watcher.py)、ZCode/dsh session helper | 配置指纹、有效配置变化后的原会话续接、项目归属和错误事件检查已实现；pane 级身份仍有缺口 |
| 运维与调度 | [burn-watch.sh](../../burn-watch.sh)、[codexc-daily](../../codexc-daily)、[安装脚本](../../packaging/install-watchdog.sh) | 注册表发现、时段/配额、有限复燃、共享 halt 锁、日志轮转和 launchd 核验已实现；清理存在本轮确认缺陷 |
| 燃料与质量记录 | [ck-prompts.py](../../ck-prompts.py)、[ck-fuel-packs.py](../../ck-fuel-packs.py)、[ck-morning.py](../../ck-morning.py)、[ck-quality-trend.py](../../ck-quality-trend.py) | 改进燃料、游标、耗尽等待、晨报和质量趋势已实现；尚无统一用量归因与项目硬预算 |
| 状态与交互 | [ck-interaction.py](../../ck-interaction.py)、[桌面源码](../../desktop/CodingKeeperBar.swift) | CLI 状态与 Swift 菜单栏已存在；当前桌面实机交互仍需补验 |
| 工程验证与交付 | [tests/run-all](../../tests/run-all)、[CI](../../.github/workflows/harness.yml)、[install.sh](../../install.sh) | full 离线门禁与 CI 制品已存在；标准版本分发和升级通道尚未完成 |

## 当前待办及优先级

| 优先级 | 待办 | 类型 | 完成标准 |
|---|---|---|---|
| P1 | 清理函数按标题误删正常会话，部分活链也未保护 | 已隔离复现的行为缺陷 | 以明确归属/ID 决定删除；所有活链与 retry 在所有匹配分支受保护；双库动态回归先红后绿 |
| P2 | 清理遗留派生记录，单库失败静默造成双库差异 | 已隔离复现的一致性缺陷 | 按真实 schema 完成实体及派生物清理，关联约束有效；单库失败可追溯、可重试；动态关系与失败回归 |
| P2 | 同 cwd 多会话的 pane/session 身份绑定 | 已复现选择器缺口；完整误验收未复现 | 启动代次、pane、进程与 session 明确绑定；同目录双 pane、历史主会话、子 agent、恢复均有回归 |
| P2 | daily 将子代理状态套用到已完成主会话 | 已隔离复现的调度缺陷 | 仅使用准确绑定的主会话判断完成；父完成、较新子失败时不得发送 continue |
| P2 | 当前版本的 Swift、GUI、在线故障切换与长时验收 | 验证缺口 | 当前版本留下无 Swift SKIP、实际桌面点击、真实 provider 切换续接、受控长时运行证据 |
| P2 | 六工具用量归因及项目预算 | 能力缺口 | worker/review/repair 的请求、token、费用归到项目/叶子；明确上限和超限暂停语义 |
| P2 | 下一版本的正式分发与升级/回滚 | 发布工作 | 按实际范围更新版本与未发布日志，产出可安装制品及经过验证的升级/回滚流程 |
| P3 | 旧队列、商业化路线和交接状态核销 | 文档/运维工作 | 当前状态有唯一入口，已完成项引用新证据，验证缺口不伪装为代码待实现 |
| 候选 | 衡量交付价值、Web/IDE、商业授权与平台扩展 | 产品决策 | 有真实用户需求和验收指标后再定范围，不将候选清单当作当前故障 |

### P1：自动清理会删除正常会话和部分活链

位置：[burn-watch.sh](../../burn-watch.sh) 的 `cleanup_probe_sessions()`，294–325 行；`patrol_once()` 在 467 行调用。此路径是日常巡逻的一部分。

删除条件只看更新时间超过一小时和标题模式，包括 `你是独立%`、`Review the single leaf%` 等；没有独立的“此会话由 Keeper 创建且允许回收”凭据。保存的会话 ID 排除条件只放在 `[codexc-headless]%` 分支，不能保护其他标题分支。

第一组私有 HOME、真实双 SQLite 夹具直接调用原函数，退出 0 且 stderr 为空。两个库中均从 5 条剩下 2 条：

- 普通旧会话 `你是独立开发者，帮我分析产品架构` 被删除。
- 被项目 `zcode-session-id` 引用的 `你是独立研究员，请保留当前会话` 同样被删除。
- 旧中性标题及最近更新的普通会话保留，过期 `replyOK` 被删除。

第二组验证活链发现范围：[fleet_furnaces()](../../burn-watch.sh) 的 60–64 行要求 queue、gate、review-leaf 三件套。正常 headless 自动初始化（[codexc-headless](../../codexc-headless) 的 635–638、1000–1028 行）只建 queue/gate，不创建 review-leaf.sh。该类已登记项目不进入清理的活链排除名单。相同过期 `[codexc-headless]` 活会话，三件套齐全的 `sess_protected` 保留，而只有正常 auto-init 文件的 `sess_auto_init_live` 在两个库均被删除。

影响是正常会话消失或原会话续接链丢失；现有 heal 换新链只能缓解后续错误，不能恢复已删除会话。上述结论来自私有夹具，不证明生产会话已经发生误删。

永久回归至少应覆盖：同名普通会话、所有受保护 ID、auto-init 项目、retry 指针、未归属会话、真正过期且可回收的自有探针，以及任一库不可用的错误分支。当前 [session-hygiene-audit.py](../../tests/session-hygiene-audit.py) 主要是源字符串断言，甚至要求存在宽泛标题模式；它没有证明删除集合正确。

### P2：删除没有真正级联到会话的派生数据

位置：上面的 watchdog sweep，以及 [codexc-review-leaf](../../codexc-review-leaf) 的 `drop_session_rows()`（172–215 行）。两条路径直接 `DELETE FROM session`，未在连接上启用外键约束；对侧栏库另行删除任务壳。

本机只读 schema 核对发现 message、session_entry、model_usage 等通过 `ON DELETE CASCADE` 关联 session；新建 Python SQLite 连接和当前 `/usr/bin/sqlite3` 连接的 `PRAGMA foreign_keys` 均为 0，未发现 DELETE 触发器代办清理。外键声明本身不足以执行级联。

私有库使用相同的关联方式，构造 session/message/part/session_entry/model_usage 各 1 条及侧栏任务 1 条。分别调用原 sweep 和原 reviewer cleanup 后，两者结果均为：session=0、tasks=0，其他四表各留 1 条；`PRAGMA foreign_key_check` 返回 3 个直接引用 session 的违规项。part 仍引用残留 message，因此没有额外直接 FK 错误，但也未被清理。

另外在私有侧栏库持有 `BEGIN EXCLUSIVE` 锁时调用原 sweep，CLI session 变为 0 条、侧栏 tasks 仍有 1 条，函数却返回 0、stderr 为空。独立库操作吞错，无法证明两边最终一致；直接 cleanup 和正常巡逻都没有可追溯的本次失败信号。

需要先落实 P1 的删除归属，再按实际工具的 schema/原生清理协议处理级联、派生索引和失败证据；补充动态关系完整性及单库失败的回归。此轮没有扫描或清理生产孤儿，也没有证明实际桌面上存在或消除了残影。

### P2：同项目多会话的选择仍然依赖启发式

[ck-watcher.py](../../ck-watcher.py) 的 `main_codex_rollout()` 已过滤子 agent，并在同 cwd 多个主会话时返回空；这是已有的安全修复。但 [codexc-loop](../../codexc-loop) 的 `find_rollout()` 目录回退没有 pane 的准确会话 ID，历史主会话加当前主会话也可使它拒绝选择。`codexc` watcher 的进程树/lsof 快路径比单纯目录扫描更精确，仍有目录回退和歧义边界，不能一概说所有 Codex 发现都只看 cwd。

相邻三工具仍按 cwd 下“最新”选择：Pi 在 186–194 行，OpenCode 在 196–214 行，Claude 在 255–263 行；`feed_turn()` 在 482 行保存这个选择后向 pane 投喂。provider helper 校验 session 属于当前项目，并没有进一步证明它属于当前 pane。

隔离选择器夹具将目标 pane 设为 A，同时提供同 cwd 的较新 B：Claude/Pi 均返回 `pane-b.jsonl`，OpenCode 返回 `pane_b_session`；Codex 在旧主会话与当前主会话并存时返回空。该复现只证明选择器身份缺口，没有执行真实 TUI，也没有证明完整 gate/review 管线已经误验收另一 pane。

下一步应绑定 pane、进程/启动代次、准确 session/rollout，并验证双 pane、历史会话、子 agent 和原会话恢复。不能用更短的 mtime 窗口代替身份关系。

### P2：daily 会把子代理失败当作主会话需要继续

位置：[codexc-daily](../../codexc-daily) 的 `latest_rollout()`（109–132 行）按全局最新 `.jsonl` 选择，不检查 `session_meta.source.subagent`；`run_now()` 在 290–291 行取该记录及 cwd，339 行据其终态判断完成，353 行向已找到的主 pane 投喂。watcher/loop 的子代理过滤修复尚未覆盖此独立入口。

私有夹具中，同项目主会话最后事件为 `task_complete`，较新子代理最后事件为 `turn_aborted`。直接运行原 `latest_rollout()`、`latest_cwd()`、`last_turn_state()` 和 `run_now()`，结果选中 child.jsonl，并向指向已完成父会话的 `%A` 记录发送 `continue`；函数退出 0、stderr 为空。目标 pane 的项目和工具检查均满足，因此现有项目校验未挡住此路径。

这里替换了 tmux 返回值和按键发送端，发送只落到私有记录文件，时段检查强制开放；没有真实按键、模型请求或生产改动。这证明原 daily 调度决策会误投喂，不等于已经观察到实机重复执行或费用损失。应统一准确主会话选择，并补父完成/较新子失败、跨项目及恢复场景的永久回归。

## 历史任务中哪些不应再算作未实现

本项目忽略目录 `.codingkeeper/queue.md` 当前 ready 未完成数为 0，review-needed 仍有 7 条旧项；这些没有被本轮改动。

| 旧任务 | 当前核对结果 |
|---|---|
| `watchdog-deploy-001` | 安装脚本已有原子复制、bootout 错误处理、三个作业的加载参数核验；本轮真实 HOME 部署审计 32 项通过、0 SKIP |
| `evidence-001` | `ck-leaf.py:345` 已有默认保留最近 50 份、活动/pending/未验收保护及 blob GC；本轮 evidence-retention 7 项通过 |
| `log-001` | `ck-common.sh:18` 已默认 `~/.codingkeeper`，`ck-log.py` 负责安全迁移；本轮 log-location 通过 |
| `env-001` | 曾经有成功 Swift 补验，但本轮探针超时、当前语法和桌面检查跳过 Swift；仍需当前补验，不能直接断定旧版本号错配就是本轮根因 |
| `watch-window-001` | 注册表完整路径修复早已实现，旧项自己已写明完成；本轮新发现的是清理归属/发现范围，不等于旧硬编码路径修复未做 |
| `edges-zcode-001` | 本轮 edges 12 项通过，没有证明当前仍失败；2026-11-10 的间歇性问题及要求的多轮稳定/定性证据仍需历史核销 |
| `fd-inherit-001` | 当前 `spawn-if-unhalted` 使用 `close_fds=True`；`tests/watchdog-deploy-audit.py:564` 已有真实 watchdog/锁、真 nohup、假长命 runner 回归，检查 fd 9–12 不继承且 watchdog 死后锁可重取；本轮通过。不是缺少行为测试 |

同样已经实现的还有：验收 pending 的 schema/路径/任务/manifest 校验，共享 acceptance 锁保护人工 halt 与复燃，以及 Codex watcher 的事件水位竞争修复。空队列 burn 与夜间接管现在默认关闭、需要 opt-in；不能沿用“默认自动烧钱”的旧结论。耗尽等待的全源码扫描也已受 60 秒节流，而非每轮都全量扫描。

本地 `loop.halt` 内容为 `review changed candidate`，没有 pending 验收事务。本轮保留其状态；它说明上次候选在审查期间变化而停住，不足以认定存在未修复的验收事务错误，不能直接清 halt 或勾选旧任务。

## 当前还缺哪些验收与产品化工作

真实工具历史应采用较新的证据：[2026-11-20 发布收敛](2026-11-20-release-convergence.md)记录 Codex/OpenCode/ZCode 的双回合及原会话续接；随后 [KeyDrop 恢复](2026-11-20-keydrop-provider-recovery.md)已完成 Claude/Pi/dsh 的同类验证。不能把更早的 401/504 当作这三工具今天仍不能用。

当前版本仍欠以下独立证据：

- 六工具真实 provider 故障后，变更有效配置并自动续接原会话的完整过程；已有离线假 CLI 故障注入不替代该实机流程。
- 当前已安装桌面的展开/收起点击、等待/暂停计数和退出后的状态刷新。本轮 Swift 探针超时；历史 Swift 通过及旧候选点击通过不能自动覆盖当前 GUI。
- 当前版本受控长时任务、暂停/崩溃恢复及清理后的资源稳定性。历史真实任务和无人值守记录存在，仍需明确当前版本、运行时长、任务结果和资源曲线。
- 当前真实业务的交付价值。receipt 数、审查轮数和 gate 重试是机械质量记录，还不足以证明用户任务更快完成或产出更有用。

[2026-11-25 实装验收](2026-11-25-installed-qualification.md)已覆盖私有真实 Codex TUI 的草稿、Shift+Enter、detach/reattach，未提交真实模型请求；不能把“真实终端一项都没验过”当作现状，也不能据此认定在线切换和物理键盘/IME 已验收。

`fuel`（[codexc](../../codexc) 的 925–968 行）目前只接 cc-switch 的 codex/claude/pi/opencode，输出日/月 USD 与请求数，不汇总 token、不归因到项目/叶子，也不包括 ZCode/dsh。watchdog 的 ZCode 聚合 token 日志不是统一计量。项目级每日 token/费用/调用硬上限应覆盖 worker、review、repair；现有超时、重试次数和无产出燃料上限不等价于费用预算。此项是能力建设，尚非已经实现却失效的 bug。

正式分发仍待收敛：本地 `VERSION` 为 2.1.0，自 2026-11-02 起未变；当前 HEAD 比本地 v2.1.0 多 110 个提交，CHANGELOG 有多条“未发布”。安装入口主要是仓库软链及可选本机 Swift 编译，watchdog 再独立复制；CI 是离线测试与证据上传，不生成或发布正式安装包。应在核心问题处理后确定版本、制品、升级和回滚流程；本轮没有联网核对 GitHub Releases，不宣称远端不存在其他发布。

[COMMERCIALIZATION](../COMMERCIALIZATION.md)仍说 fuel 已显示 token，使用旧日志路径，并把已有 CLI/桌面状态能力写成未来候选；这些属于文档漂移。Web 面板、IDE、商业授权和跨平台扩展仍是产品取舍，不应被表述为全部承诺必须补齐的当前功能。

## 验证记录与证据

- 当前完整离线运行：`tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-source-review-2026-12-06-full.json`；产物 `/private/tmp/ck-tests-88ngos23`。2026-12-06 01:38:02Z–02:15:53Z 完成，56/56 个顶层计划检查齐全，52 `pass`、3 `pass_with_skips`、1 `report`（keys 只做清单，不调用模型）；状态 `passed_with_skips`，退出 0，无失败/遗漏，`cleanup_complete=true`、`cleanup_errors=[]`。
- full 的覆盖边界：syntax 的 Swift 探针在 90 秒超时，desktop 探针在 120 秒超时，两处 Swift 层 SKIP；这没有证明桌面代码编译通过，也没有确定本次探针超时的环境根因。隔离 HOME 的 watchdog-deploy 跳过 2 个真实安装探针，已由下列真实 HOME 补验单独覆盖。四工具 TUI、headless、provider-supervisor、review-leaf、runner-boundaries、故障注入和 conformance 均通过。
- 本轮私有安全复现的保护断言仍按预期失败，daily/派生清理/双库失败复现也仍存在；它们尚未纳入仓库永久测试。因此 full 无失败不推翻已确认缺陷，反映的是现有测试覆盖边界。
- 当前真实 HOME 补验：`python3 tests/watchdog-deploy-audit.py -q`，32 项通过、0 SKIP，退出 0；日志 `/private/tmp/ck-source-review-20261206-vzt8whdh/real-home-deploy.log`。其中真实安装探针对已安装 runtime/plist 做只读比对，其他行为测试使用隔离夹具；没有重装或重载 launchd，也不证明当前桌面或模型健康。
- 本地归档的同 SHA CI：`~/.codingkeeper/verification/2026-12-04-validation-budget/closure-result.json`，记录 2026-12-05 检查完成、run `47490684638` 成功、56 项完整、清理完成。已再次核对 `ci-evidence/ci-report.json` 和 `run.json` 的 SHA256。它能关闭“当前源码尚未完成 CI 交付”的历史疑问；不证明远端今天的服务实时状态，本轮未查询远端。
- 最终 `python3 tests/docs-check.py` 与 `git diff --check` 通过。工作区仅本记录与 `docs/plans/README.md` 两份审计文档有变动，未修改产品代码、回归测试或真实运行状态，未提交。

私有复现证据根：`/private/tmp/ck-source-review-20261206-vzt8whdh`：

| 文件 | 内容与限制 |
|---|---|
| `session-cleanup-result.json` | 原 sweep 误删普通/活跃指针会话，双库前后 ID |
| `headless-live-cleanup-result.json` | auto-init 与三件套项目的活链保护对照 |
| `cleanup-safety-repro.py`、`cleanup-safety-latest.json` | 可重复执行的普通/活链保护断言；原函数退出 0，但两个保护断言失败，脚本按预期退出 1 |
| `cleanup-derived-repro.py`、`cleanup-derived-result.json` | 原 sweep/reviewer 删除后派生表遗留及 FK 检查；合成关系 schema |
| `cleanup-lock-repro.py`、`cleanup-lock-result.json` | 锁住私有侧栏库时，原 sweep 静默产生双库差异 |
| `session-selection-result.json` | A pane 选择较新 B、Codex 历史主会话歧义；仅选择器验证 |
| `daily-subagent-repro.py`、`daily-subagent-result.json` | 原 daily 决策选择较新失败子代理，向已完成父 pane 记录发送 continue；假 tmux 与只记录发送端 |
| `zcode-schema-constraints.json` | 真实库只读 schema/外键/触发器核对；不含会话内容 |
| `lib/burn-watch-library.sh`、`session-selection-library.sh` | 按现有审计方式提取原函数，未修改产品代码 |

`burn-watch.sh` 的本轮 SHA256 为 `b88b72d70caf0822d0874b3382ed042a5d16d99ef46d11337909da7a090d84df`；`codexc-review-leaf` 为 `ce1cce4c130ccd3bc622abe326de3d7cf04602eb598813e6c19b8d31dc134202`；`codexc-daily` 为 `900b12329a3020cb2a01bbc2127f425a72985f088baaf02699307b7e2e4d9dc4`。临时夹具和报告保留用于复核；它们不是生产数据库备份。

## 交接与未解决项

后续建议顺序：先用永久回归修复清理的误删和关系一致性，再完成 pane/session 绑定与 daily 主会话判断；随后补当前实机验收、统一用量预算与下一版本分发。旧队列和当前状态文档应随证据核销，避免让自动任务重复处理已完成实现。

本轮完成的是审计与可核对待办，不是上述问题的修复；没有把任何真实任务改成 done，没有改动真实会话或恢复正在停靠的 runner。
