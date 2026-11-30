# 来源、许可证与个人改动

## 来源与授权

Java 后端源自 [G-Pegasus/zhiguang_be](https://github.com/G-Pegasus/zhiguang_be)。React 前端源自 [G-Pegasus/zhiguang_fe](https://github.com/G-Pegasus/zhiguang_fe)。项目维护者已确认取得原开发者对本项目的发布授权。原有源码版权归原权利人，第三方组件依照各自的许可证。

GitHub 发布分支保留原开发时间线及作者记录，并在独立副本中清理敏感历史。本地工作区保留原提交。JWT 签名密钥由初始化脚本生成，数据库及服务凭据通过环境变量注入。

## 本次改动

| 改动 | 证据 |
| --- | --- |
| 知汇本地 profile、Compose、独立 SQL 夹具、凭据初始化、健康验证 | `compose.yml`、`application-knowhub.yml`、`scripts/init-local.ps1`、原生服务与 Compose 静态校验记录。 |
| JWT 测试生成临时 RSA 对 | `JwtServiceTest` 从 classpath 私钥改为内存 PEM；真实测试通过。 |
| 关注状态幂等和 Outbox 同事务回滚 | 修改 `RelationServiceImpl`、`RelationMapper.java`、`RelationMapper.xml`。重复关注先复现后修复；回归和故障测试见 [TEST_REPORT.md](TEST_REPORT.md)。 |
| HTTP 验证与 Feed 冷热对照工具 | `scripts/check_core.py`、`scripts/check_follow_rollback.py`，固定夹具和脱敏证据。 |

JWT、关系 Outbox/Canal、计数 Bitmap/Lua、Kafka 聚合、分级缓存和热点检测均来自原项目。自己的简历条目聚焦复现、测试、真实修复与可复现实验。

## 社区前端接入

前端的发布版本见 [KnowHub-web](https://github.com/ParkChoa6/KnowHub-web)。二次开发包括前端同源代理、密码登录入口、可运行的本地发帖与搜索、前后端 Compose 编排，以及基于真实页面和 API 的验收。Java 本地配置新增磁盘存储、MySQL 搜索和关注主表读路径，并修复 Feed 缓存顺序、发布后的缓存刷新和详情缓存的可见性检查。
