# 执行计划与交接

跨模块、跨会话或需要多轮验证的工作使用仓库内计划，避免任务只存在于聊天上下文。小改动直接在变更说明中记录即可。当前导航见 [文档总览](../README.md)。

计划文件使用 `YYYY-MM-DD-topic.md`，从 [模板](TEMPLATE.md) 开始，明确用户结果、范围、硬约束、步骤、测试与证据。状态使用进行中 / 已完成 / 阻塞；只有实际验证完成才能写已完成。阻塞项注明缺什么、可独立继续什么以及下一步。

续接时先核对物理 cwd、origin、Git 状态，再读计划、相关实现和最近验证记录。保留已有工作；不要根据旧计划重新创建退役目录。历史执行结果不能自动复用于变化后的源码。

当前记录：

- [2026-12-04 暂停恢复回归预算与覆盖](2026-12-04-validation-fixture-budget.md)

- [2026-11-28 新手引导体验燃料](2026-11-28-newcomer-guidance-fuel.md)

- [2026-11-26 审计问题修复](2026-11-26-audit-fixes.md)

- [2026-11-26 全源码审计](2026-11-26-full-source-audit.md)

- [2026-11-25 实装漂移与真实交互验收](2026-11-25-installed-qualification.md)

- [2026-11-23 最终复审、提交与推送](2026-11-23-final-review-push.md)

- [2026-11-20 从 KeyDrop 恢复工具配置](2026-11-20-keydrop-provider-recovery.md)

- [2026-11-20 发布验收收敛](2026-11-20-release-convergence.md)

- [2026-11-20 并行源码审计与回归修复](2026-11-20-parallel-bug-audit.md)

- [2026-11-20 发布复核与边界修复](2026-11-20-post-review-gate-boundaries.md)

- [2026-11-19 在线响应与会话续接验收](2026-11-19-online-release.md)

- [2026-11-19 发布前实机验收](2026-11-19-release-smoke.md)

- [2026-11-19 Provider 等待与回合超时](2026-11-19-provider-wait-timeout.md)

- [2026-11-16 Provider 配置切换后自动恢复](2026-11-16-provider-recovery.md)

- [2026-11-16 Codex 子 Agent 日志隔离](2026-11-16-codex-subagent-watcher.md)

- [2026-11-15 harness 与文档体系](2026-11-15-harness-docs.md)

完成时将实际结果、失败注入、最终命令及未验证边界留在同一文件。新增重要记录在此登记；引用相关审计时保留日期，避免把历史事实写成当前默认。
