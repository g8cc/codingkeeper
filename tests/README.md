# CodingKeeper 测试指南

统一入口是 `tests/run-all`。完整开发流程见 [CONTRIBUTING](../CONTRIBUTING.md)，整体契约见 [HARNESS](../docs/HARNESS.md)，其他指南见 [文档总览](../docs/README.md)。测试默认离线，不发送模型请求。

## 环境与常用命令

macOS、Bash 3.2、Python 3.11+、tmux 3.5+、sqlite3。Swift/AppKit 用于桌面检查；健康探针失败会明确 SKIP，不能称桌面已通过。完整 integration 与故障注入需要数分钟以上，首次 Swift 缓存可能更慢。

```bash
tests/run-all --help
tests/run-all --list                     # 实际阶段、profile 和自动发现的 audit
tests/run-all --list --json              # 供脚本读取，不启动隔离世界
tests/run-all --profile quick            # syntax + unit + conformance + docs
tests/run-all --suite zcode-session      # 一个审计；可重复 --suite
tests/run-all --suite window --suite zcode-window
tests/run-all syntax unit docs           # 阶段子集
tests/run-all                            # 无参数就是 full
```

## 阶段与发现规则

| 阶段 | 内容 | 证据边界 |
|---|---|---|
| syntax | Bash 语法、Python 编译、Swift 探针/类型检查 | Swift 可能跳过；不等于真实桌面运行 |
| watchdog | 看门狗内嵌 selftest | 不调用真实 launchd |
| unit | loop/headless 内嵌 selftest | 共享规则与基础行为 |
| audit | 自动发现并排序 `tests/*-audit.py` | 假 CLI、临时仓库、私有进程及状态 |
| integration | Codex/Claude/Pi/OpenCode 四组真实私有 tmux 场景并行，再跑 headless | 真实 tmux + 假 worker/reviewer，无 API 依赖 |
| faultinjection | 进程终止、欺骗、超时、队列改写 | 失败必须阻止虚假验收并清理夹具 |
| conformance | tmux 按键、入口及默认不变量 | 部分为静态声明断言，不替代行为回归 |
| docs | 本地链接、顶层文档索引、导航及完整提交门禁约定 | 不请求外链，不证明全部说明语义 |
| keys | 隔离 HOME 中的本地二进制/配置库存 | 仅报告，不验证真实用户凭证或服务 |

`prompts` 的 shell 夹具拥有独立进程组，成功或超时后都先回收自有子进程再删除临时世界；回归检查超时不遗留写入进程且保留无关进程。真实队列流程的墙钟预算与业务断言分别维护，不以增加预算替代状态验收。

`syntax` 自动编译根目录的 Python 模块、`packaging/` 与 `tests/` 下的 Python 文件，以及无扩展名的 `codexc-review-leaf`。`harness-runner` 在临时仓库注入语法错误，验证用量模块、打包入口和新增模块的错误会阻止通过。`python-static` 另用 AST 检查这些源码里的重复字面量字典键，避免字段被静默覆盖。

quick 用于迭代，full 是提交与发布前完整离线门禁；pre-commit 固定 full。测试名以 `--list` 为准，不能把阶段与 audit 套件名称混用。

`transport` 验证断线页脚、输入后回车前断线、人工暂停优先与历史文本对照。`session-binding` 验证快速重连、代次变更和暂停写入失败。`runner-boundaries` 验证修复回执重查、旧控制器格式兼容，以及后续人工对话的显式摘要与原回执边界。

`session-safety` 使用私有 HOME、真实 SQLite 关联、进程持有文件与假 tmux 返回值，验证误删保护、级联、双库失败/重试、运行中与被杀 disposable、daily 父子会话及多会话选择。它不调用模型，也不证明真实桌面清理结果；该套件新增时 full 清单为 57 个顶层检查。

`native-startup` 是离线审计：使用假 CLI/tmux 和真实 PTY，覆盖加载标题等待、attach 失败、凭证隔离、分片终端查询、未提交草稿/换行、断开重连、登录门、取消与清理错误。它不会运行真实 Codex。加入时 full 清单为 58 个顶层检查；当前阶段与套件清单以 `tests/run-all --list` 为准。真实原生冒烟仍只出现在 manual 清单。

所有 `*-audit.py` 自动接入，无需追加硬编码名单。新增测试须核对清单中能发现它。可选 `native-startup-smoke.py` 和 `benchmark-status.py` 属于人工入口，清单单独列出，不纳入默认套件；前者会启动真实 Codex，后者比较指定版本性能。

报告中的检查数量是顶层命令/汇总行数，不是测试用例数。例如 2026-11-23 的 full
清单为 56 项：43 个 audit 套件、5 个 integration、2 个内嵌 unit，以及 syntax、
watchdog、faultinjection、conformance、docs、keys 六项。一个 audit 可以包含数十个
用例；`keys` 仍仅为库存报告。新增既有套件内的回归不会增加顶层行数。
用例、断言、场景数量不能混加为覆盖率，也不证明无缺陷或下游产品达到商用要求。

watchdog-deploy 的实装检查比较全部运行脚本与共享 helper，以及按当前 HOME 重定位的
三个 launchd plist（比较解析后的配置，不要求 XML 排版一致）。只有两组均未部署时
明确 SKIP；部分安装、整组缺失或内容漂移必须失败。离线夹具另覆盖逐文件缺失与漂移，
但隔离 HOME 的 full 不能代替真实 HOME 的安装检查或 launchd 当前加载参数核对。

## 可选原生终端验收

```bash
python3 tests/native-startup-smoke.py
python3 tests/native-startup-smoke.py --exercise-input
python3 tests/native-startup-smoke.py --exercise-input --local-fixture
python3 tests/native-startup-smoke.py --mode direct --timeout 30
```

默认等待真正的输入或认证/信任界面，不以加载标题认定就绪；不会自动登录或确认信任门。`--exercise-input` 仅在输入编辑器可见后粘贴未提交的双行固定草稿，再 detach/reattach 并核对草稿保留；使用显式粘贴边界和原样 LF，禁止 tmux 将其替换为 Return，不发送 Enter。认证门或任何一步未取得证据均失败，不能用“启动可见”冒充输入/重连通过。

使用私有 HOME、XDG 目录、项目及 tmux socket，并从允许列表构建环境，不继承 provider 凭证。`Artifacts:` 下保留各模式屏幕、终端字节和原子写入的 `report.json`；报告记录版本、各阶段、错误及最终清理。detach 时持续读取终端尾部输出，直至 attach 客户端退出。启动异常、SIGINT/SIGTERM 取消同样执行整体清理；清理期间再次取消只记录退出状态，允许有超时上限的清理完成，清理失败使结果非零；不终止其他用户的 tmux 服务。原生入口可能初始化 CLI 自身 daemon，不提交模型任务；这不证明模型响应、provider 恢复或桌面交互。

`--local-fixture` 显式启用临时 loopback provider，仅将新建的私有项目标记为可信，以避开真实登录/信任门对终端验收的影响。它提供本地模型目录，拒绝所有非 GET 请求；任何模型请求尝试都会使验收失败，报告仅记录方法和路径，不保留请求体或凭证。结束时关闭本地服务。此模式运行真实 Codex/PTY，只证明终端输入与重连，不能替代真实 provider 或模型验收；不用夹具时出现登录门应保留失败边界。

## 隔离、报告与保留

`tests/isolate.py` 建立私有 HOME、TMPDIR、工具状态目录、tmux socket 和进程组，重置继承的 `CODEX_*` / `CODEXC_*`、tmux 等运行配置，并屏蔽桌面通知。它不是操作系统网络沙箱；离线行为依靠测试使用假 CLI 和显式门控。结束时终止本次进程组和私有 tmux；取消退出非零，清理失败不能得到通过结论。夹具自己创建的新 session/daemon 要由对应测试显式管理。

```bash
tests/run-all --keep-artifacts --report /private/tmp/ck-full-report.json
# 在具有完整工具链的环境强制拒绝已识别跳过项：
tests/run-all --profile full --strict-skips --keep-artifacts
```

成功默认删除整个 `Test artifacts` 私有目录；失败自动保留以便排障。`--keep-artifacts` 保留成功日志；`--report` 将原子 JSON 结果写到指定绝对位置，不受 scratch 清理影响。外部报告中的日志路径只有在产物仍保留时可用。仓库内报告必须写入忽略的 `.codingkeeper/`，防止误覆盖源码。产物可能含夹具源码，勿上传真实用户会话或凭证。

报告包含 schema_version、源码 revision、选中阶段、预计检查、实际结果、退出码、耗时、日志和跳过提示。runner 先完成阶段结果，isolator 再补最终退出码与 cleanup_complete/cleanup_errors；观察到 running 仅表示尚未形成完整结果。revision 不代表工作区没有未提交改动。

- `pass`：命令成功，未发现标准 SKIP 提示。
- `pass_with_skips`：命令成功但有覆盖未执行，顶层为 `passed_with_skips`。
- `report`：keys 本地库存，不当作服务验收。
- `fail` / 顶层 `failed`：失败、缺少预计检查、严格模式跳过或清理错误。
- 顶层 `cancelled`：收到取消，已有日志与结果保留。

SKIP 识别包括行首 `SKIP:` 和 unittest 的 skipped 汇总/逐项提示；并非通用测试输出解析。`--strict-skips` 只拒绝实际检测出的跳过，不代表运行了未安排的真实设备或在线测试。

## 新增和修复回归

`review-leaf` 通过实际 `ck-review-process.py launch/cleanup` 核验审查组 TERM 退出、延迟临时目录清理、忽略 TERM 后强制回收与无关进程保护；不以 50 毫秒墙钟内的直接组信号模拟生产清理。

先用最小夹具证明旧实现失败，再修改共享根因。断言用户结果、退出码、精确候选、状态/会话归属和生命周期；不能只断言函数名存在或照抄实现。覆盖错误/空输出、超时、重启、人工停止、并发编辑和相邻工具。测试自己的子进程必须在 finally/tearDown 清理，验证应早于夹具自然退出时间，避免把自然结束误当强杀成功。

较大的测试映射见 [CONTRIBUTING](../CONTRIBUTING.md)。典型选择：

| 能力 | 套件 |
|---|---|
| Codex 原生连接身份与代际/传输绑定 | codex-rpc、session-binding；请求关联、辅助会话隔离、WebSocket 分片与有界失败、原样转发及清理；所选 Unix socket 符号链接兼容、普通文件/断链拒绝、外部入口保留；resume 权限继承、新建权限参数及提示分隔符保护 |
| 队列与精确候选验收 | acceptance、leaf-runtime、leaves、burn-runtime、evidence-retention |
| 工具会话与派生数据 | zcode-session、dsh-session、session-hygiene、relocation |
| 时段、配额与人工会话 | window、zcode-window、watch-window、zcode-quota、interaction |
| 启动、续命和日常调度 | startup、night-loop、loop-daily、tool-watchers |
| Gate/review 中断与恢复 | runner-boundaries：阶段与预算保留、明确 403 分类、recheck 候选和完成回执固定、后续队列任务恢复；review-leaf：交互审查项目 allowlist、输入框延迟就绪与用量预留边界、只读最终裁定；burn-runtime：owner SIGKILL 后 worker/精确登记清理与 live sibling 登记保护 |
| Codex 主/子会话隔离与 429 续跑 | codex-watch、pane-rollout：pane 进程文件归属、无证据拒绝历史回退、loop、主回合发送及子 Agent 完成隔离 |
| 会话轮次耗尽 | turn-limit、session-binding、tool-watchers、zcode-session、dsh-session。覆盖明确错误、草稿、归属、长文本粘贴与单次提交、续接原工单和修复反馈、重复触顶与无重复回执。使用本地夹具，不验证外部供应商 |
| Provider 配置切换后恢复 | provider-config、provider-supervisor、provider-headless：有效配置、Pi 凭证优先级和插值、dsh 分层补丁、exact resume、实际进程、草稿/归属/预算与任务连续性 |
| 燃料、领域包和晨报 | prompts、fuel-extension、product-fuel。含两个可选包的隔离启停、按顺序保留与完成、全部目录加 128 份自定义方向 |
| 状态性能与日志 | status、quality-trend、log-location |
| 部署、版本制品与桌面 | release（源码 archive 校验、隔离安装/升级/回滚与状态保留）、watchdog-deploy、watchdog-install、install-deps、desktop、swift-gate |
| Harness 自身与文档 | harness-runner、harness、isolate-cleanup、docs |

共享队列、gate、review、迁移和登记在 `ck-common.sh` 维护；改共享规则必须核对 TUI/headless 两条实现。ZCode/dsh 协议均用假 CLI 回归，不能以本地协议测试承诺未来版本兼容。

## 提交门禁与 CI

每个克隆启用一次：

```bash
git config core.hooksPath .githooks
```

pre-commit 执行 `tests/run-all --profile full`，失败拦截提交；测试不能自动证明每个修复都有对应回归，仍需代码审查。GitHub Actions 在 macOS 上安装 tmux、选择 Python 3.11 并运行同一入口，始终尝试上传 JSON 与完整隔离产物，保留 7 天。CI 配置文件为 `.github/workflows/harness.yml`；没有推送运行结果时只能说已配置。

CI 证据收集保留普通文件、隐藏日志与目录，排除编译缓存、socket、FIFO 和符号链接，
不沿链接读取隔离目录之外的内容。`harness-runner` 直接执行 workflow 中的收集命令，
覆盖成功/失败报告、缺失产物、损坏报告与复制错误；测试执行和产物收集都成功后，
才能报告整个 CI 通过。

失败时先查看报告的失败检查和 full log，再按 [排障手册](../docs/triage-playbook.md) 回到相同用户视图验证。真实模型、原生 TTY、已安装桌面二进制和 launchd 冒烟按 [发布指南](../docs/RELEASE.md) 独立记录。
