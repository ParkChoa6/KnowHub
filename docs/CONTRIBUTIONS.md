# 来源、许可证与个人改动

## 来源与授权

[上游仓库](https://github.com/G-Pegasus/zhiguang_be) 基线 `aa2b50c`。检查了仓库文件、可见 Git 历史、README 和授权关键词，未找到适用于原项目的开源许可证。Maven Wrapper 自带的第三方授权说明只适用于对应文件。GitHub 公开可见不等于取得独立重新发布的授权。本次保留 upstream 远端及原提交，在本地工作区完成复现与学习。外部发布前需要明确授权。 [GitHub 许可证说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

历史中存在 JWT 私钥路径，按已经公开处理；也发现过应用配置命中凭据形态，仅检查路径和类型。当前业务配置使用环境变量，本次新增本地 RSA 对及数据库、Redis 密码；Git 和 Docker 构建上下文均排除本地密钥、运行目录、环境文件、日志。保留原历史，未复制旧密钥到运行环境，也未重写历史。

## 本次改动

| 改动 | 证据 |
| --- | --- |
| 知汇本地 profile、Compose、独立 SQL 夹具、凭据初始化、健康验证 | `compose.yml`、`application-knowhub.yml`、`scripts/init-local.ps1`、原生服务与 Compose 静态校验记录。 |
| JWT 测试生成临时 RSA 对 | `JwtServiceTest` 从 classpath 私钥改为内存 PEM；真实测试通过。 |
| 关注状态幂等和 Outbox 同事务回滚 | 修改 `RelationServiceImpl`、`RelationMapper.java`、`RelationMapper.xml`。重复关注先复现后修复；回归和故障测试见 [TEST_REPORT.md](TEST_REPORT.md)。 |
| HTTP 验证与 Feed 冷热对照工具 | `scripts/check_core.py`、`scripts/check_follow_rollback.py`，固定夹具和脱敏证据。 |

JWT、关系 Outbox/Canal、计数 Bitmap/Lua、Kafka 聚合、分级缓存和热点检测均来自原项目。自己的简历条目聚焦复现、测试、真实修复与可复现实验。

## 社区前端接入

React 社区页面来自 [G-Pegasus/zhiguang_fe](https://github.com/G-Pegasus/zhiguang_fe) 的 `fef10df`，相邻工作区保留来源及 7 条上游提交。审查可见文件与历史未发现项目许可证。二次开发包括前端同源代理、密码登录入口、可运行的本地发帖与搜索、前后端 Compose 编排，以及基于真实页面和 API 的验收。Java 本地配置新增磁盘存储、MySQL 搜索和关注主表读路径，并修复 Feed 缓存顺序、发布后的缓存刷新和详情缓存的可见性检查。
