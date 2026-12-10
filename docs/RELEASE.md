# 验证、发布与回滚

源码通过测试、安装副本更新、真实用户流程通过是三项独立事实。开发约束见 [CONTRIBUTING](../CONTRIBUTING.md)，状态边界见 [STATE-CONTRACTS](STATE-CONTRACTS.md)。不要把历史报告的全绿当作本次发布的证据。

## 发布前验证

```bash
pwd -P
git remote get-url origin
git status --short --branch
tests/run-all --profile full --keep-artifacts --report /private/tmp/ck-release-report.json
```

核对完整检查已执行、失败为零、报告中的跳过项与环境限制明确记录。正常开发允许 Swift 工具链探针失败时标 SKIP；要把桌面能力作为本次发布承诺，必须修复工具链再验证。`--strict-skips` 可以把已识别跳过项设为失败，不能据此补出从未运行的真实用户测试。

审查本次 diff、回归与当前指南；更新 `CHANGELOG.md` 和需要变化的 `VERSION`，版本选择依据实际发布范围。记录真实验证的 commit/工作区状态，不把夹具结果写成在线供应商健康。

## 按变更选择人工冒烟

| 变更 | 必须观察的用户结果 | 离线测试不能替代的部分 |
|---|---|---|
| TUI 启动/按键/信任门 | 新会话可见、输入与换行正确、detach/reattach 可用 | 真实终端能力协商、权限弹窗、已安装 CLI 版本 |
| 桌面 | 计数、等待/暂停、点击展开、退出后的状态刷新 | 已安装二进制和实际 AppKit 显示 |
| ZCode/dsh 协议或迁移 | 同一项目续接、失败后 ID 保留、侧栏归属正确 | 真实数据库 schema、当前 CLI 事件协议 |
| 看门狗/launchd | 实际服务指向目标版本，人工 halt 不被清除 | 真实 launchd 调度与安装路径 |
| 业务 gate 或浏览器 | 回到同一用户界面完成被修复流程 | 真实设备、浏览器及项目业务断言 |

可选 `python3 tests/native-startup-smoke.py` 等待真实 Codex 的可用输入或认证界面；加 `--exercise-input` 会检查未提交的双行草稿与 detach/reattach，不发送 Enter，不自动登录或确认信任门。使用私有 HOME/XDG/socket 和不含继承凭证的环境；可能初始化 CLI 自身 daemon。保留 `Artifacts:` 中的版本、屏幕、字节流和 `report.json`，核对各阶段及 `cleanup_complete`，不能只看进程退出。离线 `native-startup` 审计不启动真实 CLI；原生入口只在适合的人工环境显式运行，详见 [测试指南](../tests/README.md)。`--exercise-input --local-fixture` 使用临时 loopback provider 和仅私有项目的信任配置验证真实 CLI 输入与重连；非 GET 请求被拒绝，模型请求尝试必须使结果失败。此结果不能替代真实 provider/模型验收；无夹具时的登录门失败也应保留。重复取消不得跳过有时限的最终清理。真实模型自检可能消耗额度，应独立获得任务授权并记录工具版本、时间与结果。

## 安装或部署

1. 确定发布目标、当前运行实例和原版本备份。检查安装脚本将写到的路径及将操作的服务，不在测试阶段顺手安装。
2. 先停止目标实例，或准备验证后的新 inode 再原子替换；禁止原地覆盖正在被 Bash 读取的脚本。
3. 在已授权的部署范围运行安装操作。`install.sh --no-desktop` 只更新 CLI 软链、明确跳过菜单栏二进制构建，适用于桌面进程仍运行而需要先修复 CLI/runtime 漂移的场景；无此参数时仍按默认行为构建桌面。`--with-tmux` 可与其组合。`packaging/install-watchdog.sh` 有独立服务影响；修改前阅读当前脚本，而不是照抄历史机器的服务路径。
4. 比较全部 runtime 脚本与共享 helper，不能只比主 watchdog；核对三个已安装 plist
   及 launchd 当前加载参数。通过真实可执行路径、版本和用户视图确认生效。
   只看到仓库 HEAD 更新不能证明部署成功，磁盘副本更新也不证明长驻进程已重新加载。

本仓库的 GitHub Actions 运行相同 full profile 并上传日志/报告；它不安装本机服务、不读取真实工具凭证、不发布制品。远端 CI 结果需要在推送后另行查看，创建 workflow 文件本身不代表 CI 已通过。

## 版本化源码制品

`packaging/release.py` 可将源码树封装成带版本、源码 revision、完整文件清单和 SHA-256 的自包含 tar.gz：

```bash
packaging/release.py build --output /private/tmp/codingkeeper-release
packaging/release.py verify /private/tmp/codingkeeper-release/codingkeeper-<release-id>.tar.gz
packaging/release.py install /private/tmp/codingkeeper-release/codingkeeper-<release-id>.tar.gz
packaging/release.py list
packaging/release.py rollback
```

构建器使用当前工作树（包括未提交内容），排除 Git 元数据、Keeper 运行状态、数据库、缓存和日志；release ID 同时包含 `VERSION`、Git revision 与源码树摘要。每个文件在 archive manifest 中单独校验，旁置 `.sha256` 校验整体压缩包。SHA-256 只能证明与配套摘要一致，不是发布者签名或来源认证；公开发布前必须从已审查、干净且通过 full 的源码构建并另行签名/发布。

安装器将验证后的源码解到 `~/.codingkeeper/releases/<release-id>`，通过该版本内的 `install.sh --no-desktop` 激活 CLI；安装历史位于 `~/.codingkeeper/release-state.json`，此前版本保留供回滚。默认不覆盖桌面二进制、不改 tmux 配置、不重载 launchd；确需更新 tmux 配置才显式加 `--with-tmux`。Watchdog/launchd 仍须按前节单独审查和部署。升级失败时会尝试重新激活上一已记录版本；首次安装失败若发生在 installer 部分写入后，仍需检查 `~/.codex/bin`，不要将此流程当作事务式原子替换整个目录。

可在隔离 HOME 做制品安装和 CLI 冒烟；它证明该制品可解包并由真实安装脚本激活，不证明用户正式 HOME、桌面、launchd 或模型在线健康。审计由 `release-audit` 覆盖制品完整性、危险路径、干净安装、升级、回滚和状态保留。

## 回滚与记录

部署回滚恢复已知可用的程序版本，保留用户源码、队列、会话、证据与未提交工作。需要状态迁移回退时先核对旧版本兼容性与备份，不能直接用 `git reset --hard` 或删除状态代替恢复。

记录版本、环境、执行命令、退出码、报告位置、SKIP/未验证项、人工观察、部署目标与结果。日志和快照可能含私有内容，公开报告使用必要的摘要与哈希。报告模板可参考 [执行计划模板](plans/TEMPLATE.md)。
