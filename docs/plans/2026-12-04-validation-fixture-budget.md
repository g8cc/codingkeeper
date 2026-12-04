# 暂停恢复回归的预算与覆盖闭环

状态：实现、独立复审及本机完整验收完成；交付绑定下述提交门禁和同 SHA 远端 CI。日期：2026-12-04。基线：`d8ca4f6`。

## 用户结果与验收条件

关闭 `loop-daily` 暂停恢复回归在原 15 秒内偶发超时的问题，不能以一次 full 通过替代原因分析。保留所有既有状态、心跳、完成事件新鲜度、单次投喂及真实 queue/journal/receipt 断言；不提高超时、不改成跳过、不伪造验收。

## 原因与方案

原 `paused_validation` 为状态组合测试人工创建空 Git 仓库，唯一盘点源码是 `.gitignore`，没有产品文件或任何 Git 完整性断言。已测的一个完整 review/manual 成功样本执行 7 次真实 leaf 快照，产生 42 次 Git 调用；相同样本的原生非 Git 路径只需 7 次探测。旧失败已确认发生在暂停恢复及审查之后的 Git 验收阶段。

私有同环境对照保留原 15 秒和全部断言：Bash 段正常旧夹具 7.381 秒、聚焦夹具 5.963 秒；给双方每次 Git 同样注入 0.32 秒延迟后，旧夹具 15.001 秒超时，聚焦夹具 7.939 秒通过。它证明无关 Git 快照放大了整体预算敏感性，不把注入延迟冒充历史宿主某次调用的实际耗时。

状态/新鲜度组合使用原生非 Git leaf，仍执行真实 baseline、candidate、verify、双零审查及 accept。真实 Git 完整性留在已有 Git-backed `runner-boundaries` 项目中验证，并强化源码清单和暂停期间改源拒收；不能仅删除空 Git 初始化就声称覆盖等价。

## 范围与步骤

- [x] 核对 cwd、origin、干净基线及历史失败证据，阅读排障和贡献契约。
- [x] 受控慢 Git 复现旧夹具超时，原预算下验证分层候选通过。
- [x] 调整状态夹具，保留原断言，增加慢 Git 回归及真实非 Git 证据断言；正式新回归在旧初始化下 15.077 秒失败，调整后 7.397 秒通过。
- [x] 强化 Git-backed 恢复清单，核对真实 `product.txt` 及 candidate 哈希；新增 TUI 暂停改源拒收用例在原 15 秒内 3.469 秒通过。独立正例 3.651 秒通过，禁用恢复后 `leaf_verify` 的负例 3.152 秒准确失败。
- [x] 原矩阵、相邻套件、strict quick 与 full 验收；full 56/56 检查齐全、零失败、清理完成，隔离 HOME 的两项部署跳过由真实 HOME 32/32、零 SKIP 补齐。
- [x] 独立复审源码、旧失败/新通过、状态矩阵和 Git 拒收负例证据；收窄 Git 调用计数的样本范围。

交付门槛：正常提交触发 pre-commit full，推送后核对新完整 SHA 的远端 CI、逐项报告和清理结果。提交树、完整 SHA、门禁日志及 CI 下载证据记录在下述验证目录，以最终交付记录为准；不为向源码追加同一次 CI 结果而制造新的未验收提交。

只修改测试和对应文档，不修改产品运行时、不操作其他项目、不安装或重启服务、不调用真实模型。

## 验证与证据

私有预算对照：`~/.codingkeeper/verification/2026-12-04-final-closure/loop-daily-probe/fixture-layering/`。本次正式结果：`~/.codingkeeper/verification/2026-12-04-validation-budget/`。首次历史失败保留，不用后续通过覆盖；源码提交时与推送后完整 SHA 的验证结果分别核对。

- 目标套件 4/4 通过，零缺项、零 SKIP、清理完成：loop-daily 37 项、runner-boundaries 26 项，及 acceptance、leaf-runtime（40 项）。
- strict quick 5/5 检查通过，零缺项、零 SKIP、清理完成；使用现有模块缓存，实际 Swift/AppKit typecheck 仍执行。
- 真实 HOME 的 `python3 tests/watchdog-deploy-audit.py -q` 32/32 通过、零 SKIP；未安装或重启服务。
- full 56/56 检查齐全：54 pass、1 pass_with_skips（上述两项隔离 HOME 部署探针）、1 keys 库存报告。全部退出 0、无缺项、清理完成；loop-daily 37/37、runner-boundaries 26/26，四工具及 headless 集成、故障注入均通过。

## 交接与未解决项

测试职责混合导致的预算敏感性已有受控复现、分层修复及完整验收；原矩阵 8 个原子场景全部通过，删除恢复状态写入的负例能让 4 个状态断言准确失败。正式交付仍须满足上述门禁，不把一次本机绿灯替代同 SHA 远端验收。真实模型、桌面 GUI 和长驻服务发布不是本次测试夹具修复的验收承诺。
