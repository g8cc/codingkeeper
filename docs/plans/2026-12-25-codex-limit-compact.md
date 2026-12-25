# Codex 中转站限轮先压缩再续接

状态：已完成。日期：2026-12-25。

## 用户结果与验收条件

CodingKeeper 受管 Codex TUI 收到明确会话限轮事件时，在当前线程尝试 `/compact`。只有观察到该操作结束且 composer 恢复空闲，才向原线程重投当前工单；若 compact 再次收到限轮、未能确认结果，或重投仍触顶，则走既有一次性 `/new` 工单续接；归属或 composer 不可安全确认时暂停。普通 Codex 会话和其他工具行为不变。

## 范围与约束

涉及 `codexc-loop`、`tests/turn-limit-audit.py`、`docs/PROVIDER-RECOVERY.md` 与本计划导航。保留工作区已有未提交修改。复用当前 pane/owner/project/generation 校验、工单与证据目录、暂停保护。禁止把命令发出当作 compact 成功；成功必须来自当前 rollout 新增的 clean completion。限轮再次出现必须 fallback，且总 rollover 仍受现有单次工单约束。

## 步骤

- [x] 核对 cwd、origin、状态及排障/贡献/Harness 约束。
- [x] 增加 compact 成功原线程重投、compact 或重投仍触顶后 `/new`、不确定状态安全暂停的回归，并记录基线失败。
- [x] 实现限轮处理顺序，按工单限制本次 runner 的压缩次数，检查相邻会话/错误分支。
- [x] 更新恢复文档与计划导航。
- [x] 跑目标审计和 `tests/run-all --profile full`，记录 SKIP 与真实上游边界。

## 验证记录

| 源码状态 / 环境 | 命令或用户步骤 | 结果与证据 |
|---|---|---|
| 续接时的工作区 | `python3 tests/turn-limit-audit.py` | 23/24；失败回退测试误把控制命令算作第三笔 worker 用量结算。修正断言后 24/24 通过。 |
| 新增复现，修复前 | `python3 -m unittest tests/turn-limit-audit.py -k compaction` | 2/3；重投仍触顶时实际发送 `/compact` → `/compact`，预期 `/compact` → `/new`。 |
| 首次全量 | `tests/run-all --profile full` | 64 PASS、1 FAIL、1 PASS WITH SKIPS、1 REPORT；`provider-supervisor` 的 dead observer 重连超时，报告 `/private/tmp/ck-tests-dyclkk5o/report.json`。随后单独复跑该用例通过。 |
| 修复后局部复跑 | `python3 -m unittest tests/turn-limit-audit.py -k compaction` | 3/3：再次触顶走 `/new`；压缩结果不明且输入框仍忙时暂停；`/compact` 控制命令无额外 worker 结算。 |
| 修复后专项 | `tests/run-all --suite turn-limit` | PASS；26 项，含新增不确定状态与重复触顶回归。 |
| 修复后全量复跑 | `tests/run-all --profile full --keep-artifacts` | `passed_with_skips`；67/67 检查有结果，64 PASS、2 PASS WITH SKIPS、1 REPORT，0 FAIL；清理完成。报告 `/private/tmp/ck-tests-tg4kbfl6/report.json`。`provider-supervisor` 55/55、`turn-limit` 26/26 均通过。 |

## 交接与未解决项

SKIP：Swift 工具链探针失败，Swift 类型检查未覆盖；watchdog-deploy 有 2 项因本机未部署运行副本/launchd 而跳过。keys 阶段报告 dsh 真回合跳过（离线报告）。离线夹具不能证明星驰中转站实际允许 compact 后继续，仍需真实受管 Codex TUI 验证。未运行安装或发布流程。
