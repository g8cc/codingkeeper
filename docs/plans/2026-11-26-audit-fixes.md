# 2026-11-26 审计问题修复

状态：已完成（2026-11-28）。前序 P1/P2 验收、会话归属、燃料等待和默认成本控制已完成；续接修复 headless 瞬时 park、人工暂停与复燃启动竞态、watchdog 启动竞态和日志轮转边界，并完成全量离线门禁与真实 watchdog 部署审计。

## 目标与范围

修复验收恢复信任边界、人工 halt 与验收竞态、TUI 同项目会话歧义、默认无目标燃烧及燃料等待轮询开销。保留现有燃料目录和手动选择能力；先关闭隐式成本，不删除功能。

## 步骤

1. [x] 为伪造 pending 与 halt 并发补故障注入回归；恢复校验 leaf/evidence/manifest/队列跃迁，halt 与验收共用 `acceptance.lock`。
2. [x] 为同一项目多个 TUI 主会话补回归；无法安全确定 pane 会话时 fail closed。仍无法从 rollout 文件建立真正 pane→session 身份映射。
3. [x] 将 idle burn 与人工 TUI 夜间接管改为显式 opt-in，更新用户文档和默认值/启动回归；保留手动 `CODEXC_LOOP_IDLE=1` 与 `CODEXC_NIGHT_IDLE=N`。
4. [x] 降低 exhausted fuel 状态下源码全量扫描频率：默认 60 秒，fuel/ready 每轮检查，`CODEXC_SOURCE_RECHECK=0` 保留即时复查；补间隔到期与源码变更回归。
5. [x] 跑目标套件、quick、full；记录 SKIP、测试报告和未覆盖的真实 provider/GUI 边界。

## 基线与限制

- 源码基线：df5ff8a9dc8743bc2c333400a34b3031aa09ee7d；全量门禁 53 pass、2 pass_with_skips、1 inventory report。
- 审计中确认的伪造事务和 halt 竞态均在 /private/tmp 隔离项目动态复现。
- 不调用真实模型、不清理生产状态、不点击桌面、不发布；为消除已发现的运行副本漂移，本轮按发布流程备份并原子同步了现有 watchdog 运行副本，随后重载三个 launchd 作业。备份：`/private/tmp/ck-deploy-backup-20261127-231755`。
- 必须明确记录同一 OS 用户可读写本地文件时的剩余信任边界；路径/事务校验不能冒充 OS 级隔离。

## 首轮实现与验证

- `ck-leaf.py` 现在拒绝目录外 receipt、伪造 leaf id、篡改 manifest 指纹、多行/错误 journal 绑定和多行队列跃迁；恢复失败保留 pending 供人工核对。由于 worker 与控制器仍共享同一 OS 用户工作区，恶意 worker 仍可能改写整个 `.codingkeeper/evidence`，这不是 OS 级隔离。
- `ck-watcher.py` 对同项目多个 main rollout 无法建立 pane 身份时统一返回空值；旧 subagent 过滤、符号链接和坏 header 回归保持通过。
- `CODEXC_LOOP_IDLE`、`zcodec run` 和 `CODEXC_NIGHT_IDLE` 默认关闭自动燃烧/夜间接管；显式值仍可启用。`CODEXC_SOURCE_RECHECK` 及 `CODEXC_FUEL_RECHECK` 通过 TUI tmux 环境转发。
- 已通过：`leaf-runtime` 33、`codex-watch` 11、`prompts` 17、`product-fuel` 11、`fuel-extension` 20、`startup` 23、`zcode-window` 24、`docs` 5。上述数字为当前源码本地直接运行的目标套件。

## 2026-11-27 续接复核

- 开始时确认 cwd 与 origin 正确；保留上一轮全部未提交变更。
- 在隔离临时项目用真实 `recover` 入口证明旧校验可勾选另一条 ready 任务、可沿被替换为符号链接的证据叶子写出 receipt，并会误拒任务标题中含 `- [ ]` 的合法语法；三个最小复现均在旧实现下失败。
- 恢复事务现在用 `leaf.json.task_b64`（新记录也写入 pending）绑定被勾选任务，要求 after 与 `done_queue(before, task)` 精确相等；idle 验收必须保持队列不变。恢复只接受 evidence 下的规范叶子路径，并在解析路径前拒绝叶子符号链接。旧 pending 可从既有 leaf metadata 读取任务，保持可恢复。
- 新增三条回归，并扩展恢复回归覆盖旧 pending 格式。修改后 `python3 tests/leaf-runtime-audit.py`：33 项通过。
- 首次 quick 已通过（syntax 因本机 Swift/AppKit 探针超时而 pass-with-skip；其余 unit、conformance、docs 通过），但它先于本次续接的实现修改，因此须重跑。初次 full 在 audit acceptance 阶段被人工取消，原因是审计过程中修改源码会令长跑结果失去固定源码快照意义；报告只作中断记录，不算验收。
- 剩余边界：pending 与 leaf/evidence 同处项目工作区，同一 OS 用户的 worker 可以修改整套状态；校验提升数据一致性，不提供 OS 级授权。真实 provider、GUI 点击、在线模型回合和远端发布仍不在本轮覆盖内。
- 续接复核补充：loop 在同项目“陈旧历史 main + 当前 main”并存时继续 fail-closed；仅凭 cwd/mtime 无法证明 pane→thread 归属，避免把新会话误绑到旧 pane。交互 watcher 的 300 秒活动 fallback 仍可选唯一近期候选；其余多候选继续拒绝。该策略保留安全边界，代价是无法仅靠 rollout 文件自动恢复多主会话的可用性。

## 2026-11-27 暂停与复燃并发复核

- 动态复现了 runner park 和任务验收可并发，以及直接操作 loop.halt 绕过 acceptance.lock 的路径；增加 ck pause [reason] / ck resume，并将 TUI/headless park 和自动复燃统一串行化。生产源码和当前操作文档中没有裸 touch / rm / mv loop.halt 指引。
- watchdog 复燃现在快照并比较暂停标记身份，在共享锁内有条件删除；若启动失败，以原始字节原子恢复（包括尾部换行）。并发替换的新人工暂停不会被覆盖。
- full 第一次在新增代码仍需复核时启动，审计阶段被中断；报告 /private/tmp/ck-tests-87eehth9 仅用于排障，不作为验收。
- 复审在完整回归执行中发现 headless 瞬时错误路径的相邻竞态：人工暂停可在错误分类后、自动 park 标记创建前到达，旧逻辑随后记录该人工标记的签名并在退避后自动删除。新增 test_manual_pause_between_transient_check_and_park_is_not_auto_cleared，确认旧实现会进行第二次 worker 调用且测试失败。
- 修复为 ck-leaf.py halt-park 在 acceptance.lock 内返回 created/existing 和对应标记身份；只有本次新建标记的瞬时 park 才可自动复燃。复核既存标记会停留交由人工处理。针对回归修复后通过。
- 最终目标回归：provider-headless 31、leaf-runtime 40、watch-window 48、park-revive 8 项通过；此前已通过 startup 23、codex-watch 11、docs 5。
- 真实用户 HOME 的 watchdog 运行副本已与仓库逐项一致（22/22）；三个 LaunchAgent 的 plist 与 `launchctl print` 加载参数逐项匹配，watchdog 正在运行，daily 与 watchdog-alive 处于预期的非运行/定时状态。
- 全量门禁报告：`/private/tmp/ck-20261127-all-fixes-full-final.json`，56/56 检查齐全、无失败、退出码 0，状态 `passed_with_skips`；54 项 pass、watchdog-deploy 1 项 `pass_with_skips`（隔离 HOME 跳过 2 个真实安装探针）、keys 1 项 inventory report。隔离跳过已由真实 HOME `python3 tests/watchdog-deploy-audit.py` 30/30 全绿关闭。
- 全量产物：`/private/tmp/ck-tests-e4zr77zw`。部署后补验：`tests/run-all --suite docs` 全绿、`git diff --check` 通过、真实部署审计 30/30 全绿；安装脚本三项 loaded arguments 核验通过。
- 未验证边界：真实模型/API 回合、在线 provider 健康、桌面人工点击、远端 CI/发布；离线 full 与真实部署审计均未把这些边界伪称为已验证。

## 2026-11-27 watchdog 启动并发与日志保留（已验收）

- 动态故障注入确认残余 TOCTOU：watchdog 通过 shell 的 halt 检查后，ck pause 可先于 Popen 写入人工暂停；旧实现仍启动 runner 并把复燃记为成功。新增 spawn-if-unhalted helper，在 acceptance.lock 内检查 halt 并启动子进程，与 ck pause 建立明确顺序。
- 新回归先在旧实现失败；修复后 park-revive 10 项通过，覆盖竞争暂停不启动/不成功，以及无暂停时正常启动一次。
- 巡逻持续向 codexc-watch.log 写质量趋势，却未调用 rotate_log；8.6 MB 日志确认未轮转。rotate_log 现支持 .log.gz 归档及 90 天清理，主循环每轮轮转该文件；新增压缩内容及留存行数回归通过。首次 full 的内置自检仍查旧 .txt.gz 名称，已更新为 .log.gz 并确认 watchdog selftest 通过；该轮因自检失败中断，不计验收。
- 更新 OPERATIONS.md / FUEL.md，明确空队列 burn 和 TUI 夜间接管的 opt-in 默认，以及源码等待扫描的实际间隔。
- `SWIFT_GATE_PROBE_TIMEOUT=300 tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-20261127-all-fixes-full-final.json` 已完成；Swift probe 通过，56/56 检查齐全且无失败。
- 检查并修复当前用户 HOME：22 个 watchdog runtime 文件已全部与仓库一致；三个 plist 和已加载参数一致。已按发布流程备份 runtime/plist、同步源文件、重载并核实服务；真实 HOME 部署审计 30/30 全绿。
- 部署后 `~/.codingkeeper/codexc-watch.log` 持续更新；当前约 447 KiB，低于 1 MiB 轮转阈值，因此没有人为制造归档，轮转行为已由 full/部署回归覆盖。

## 2026-11-28 大行日志轮转边界（已验收）

- 只读复审发现：当日志超过 1 MiB、但非空行数不超过保留行数时，旧逻辑计算 `old <= 0` 后直接返回。用 2 MiB 无换行输入复现，旧实现留下 2 MiB 活动文件且没有归档。
- `rotate_log` 现在在该分支把完整日志压缩追加到按年月命名的 `.log.gz` 归档，再以临时文件原子替换为空活动日志；常规多行路径仍保留最近配置行数。新增单条超大日志回归，断言活动文件清空且归档逐字节保留原内容。
- `python3 tests/watchdog-deploy-audit.py -q`：31 项通过；`./burn-watch.sh selftest` 通过；`bash -n burn-watch.sh`、审计 Python 编译和 `git diff --check` 通过。
- Full：`SWIFT_GATE_PROBE_TIMEOUT=300 tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-20261128-all-fixes-full-final.json` 退出 0；56/56 检查完整，54 pass、1 pass_with_skips、1 keys inventory report，无失败。隔离 HOME 的 watchdog 部署审计跳过 2 个真实安装探针；在真实 HOME 运行同一审计 31/31 通过，覆盖并关闭该环境跳过。产物：`/private/tmp/ck-tests-sw8f73g0`。
- 运行副本已先备份至 `/private/tmp/ck-deploy-backup-20261128-aOUvpL`，再经安装脚本原子同步。三个 LaunchAgent 加载参数已核验，watchdog 为 running 且心跳持续更新；`burn-watch.sh` 仓库与运行副本一致。
- 未覆盖边界仍是实际模型/API 回合、在线 provider 健康、桌面人工点击、远端 CI/发布。未提交代码。

## 前序验证（2026-11-27，早期续接源码）

- `tests/run-all --profile quick --keep-artifacts --report /private/tmp/ck-20261127-final-quick.json`：退出 0，报告 `passed`，清理完成。
- `tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-20261127-final-full-2.json`：退出 0，报告 `passed_with_skips`，清理完成；全部 56 个顶层检查齐全、无失败、无缺失。唯一 skip 是隔离 HOME 中 `watchdog-deploy` 的两项真实安装探针；隔离测试不会读取或操作用户的 launchd。
- 为覆盖该环境边界，已先备份 `/private/tmp/ck-watchdog-before-i2pdNE`，再运行 `packaging/install-watchdog.sh` 原子同步全部运行副本；真实用户 HOME 的 `python3 tests/watchdog-deploy-audit.py` 29 项全绿，三个 launchd 作业的 loaded arguments 核验通过，运行副本与仓库无漂移。
- full 产物：`/private/tmp/ck-tests-g9tpl6pq`；quick 产物：`/private/tmp/ck-tests-_9mkmrrp`。`git diff --check` 与受影响 Python 编译检查通过。
- 未覆盖边界：真实模型/API 回合、桌面点击交互、在线 provider 健康、CI/远端发布；这些不在本轮离线门禁中。
