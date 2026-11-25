# 知汇 KnowHub 架构与源码审计

知汇是技术知识分享社区的本地复现。上游为 [G-Pegasus/zhiguang_be](https://github.com/G-Pegasus/zhiguang_be)，本次基线为 `aa2b50c`，主分支包含 53 条提交。工作区保留 upstream 远端和历史。许可证、密钥和改动记录见 [CONTRIBUTIONS.md](CONTRIBUTIONS.md)。

社区 Web 入口由相邻 `KnowHub-web` 工作区提供，挂载在本机 `18082`。React 页面以相对路径请求 API，Vite 或 Compose 中的 Nginx 将 `/api/*` 转发到 Java 服务。

| 分层 | 入口及职责 |
| --- | --- |
| 接口层 | Spring MVC Controller 接收 DTO，Bean Validation 校验参数；Spring Security 解析 Bearer JWT。 |
| 业务层 | `AuthService`、`RelationServiceImpl`、`CounterServiceImpl`、`KnowPostFeedServiceImpl` 组织事务、缓存和事件。 |
| 数据层 | MyBatis Mapper XML 执行 MySQL SQL；`db/schema.sql` 定义 6 张表。Redis 保存验证码、令牌白名单、互动位图、增量以及 Feed 片段。 |
| 异步层 | Kafka 承载计数与 Outbox 主题；`CounterAggregationConsumer` 将增量写入 Redis Hash，周期任务用 Lua 刷写快照。关注派生数据依赖 Canal 将 MySQL binlog 投递到 Kafka。 |
| 环境差异 | 本地配置用 MySQL 做基础搜索、磁盘保存正文和图片、直接读关注主表。原 Elasticsearch、阿里云 OSS 和 Canal 路径仍保留。验证码由本地发送器写日志。 |

## 主链路与证据

| 链路 | 当前结论 |
| --- | --- |
| 认证 | 本机 HTTP 验证注册、Bearer、刷新令牌轮换和旧刷新令牌顺序重用拒绝。 |
| 关注 | 本机验证关注、取关、关注与粉丝列表、并发重新关注及 Outbox 回滚。关闭 Canal 时，页面从 MySQL 关注主表读取关系列表及计数。 |
| 点赞 | 本机验证并发重复请求只改变一次位图状态；Kafka 计数消费组读到真实事件。 |
| Feed | 本机验证匿名分页和缓存路径。分页缓存存储保持数据库顺序，发布或可见性调整后刷新缓存版本。 |
| 发布与搜索 | 本机已验证草稿、正文和图片、发布、公开详情、关键词搜索及私密访问。磁盘上传使用 JWT 和所有者校验。 |

## 后续优先级

1. 用 [部署文档](DEPLOYMENT.md) 在 Docker Engine 可用的机器跑 Compose 全栈，复核镜像启动、持久卷和停止重启。
2. 开启 Canal 后追踪 Outbox 到派生表的完整链路，重点验证 broker 确认、重复投递和关注/取关快速交替。
3. 扩展 Feed 实验到 Redis 片段层、真实分布和并发读。当前基线只支持解释这台机器上的冷、热读差异。
