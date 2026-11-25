# 知汇 KnowHub 架构与源码审计

知汇是技术知识分享社区的本地复现。上游为 [G-Pegasus/zhiguang_be](https://github.com/G-Pegasus/zhiguang_be)，本次基线为 `aa2b50c`，主分支包含 53 条提交。工作区保留 upstream 远端和历史。许可证、密钥和改动记录见 [CONTRIBUTIONS.md](CONTRIBUTIONS.md)。

| 分层 | 入口及职责 |
| --- | --- |
| 接口层 | Spring MVC Controller 接收 DTO，Bean Validation 校验参数；Spring Security 解析 Bearer JWT。 |
| 业务层 | `AuthService`、`RelationServiceImpl`、`CounterServiceImpl`、`KnowPostFeedServiceImpl` 组织事务、缓存和事件。 |
| 数据层 | MyBatis Mapper XML 执行 MySQL SQL；`db/schema.sql` 定义 6 张表。Redis 保存验证码、令牌白名单、互动位图、增量以及 Feed 片段。 |
| 异步层 | Kafka 承载计数与 Outbox 主题；`CounterAggregationConsumer` 将增量写入 Redis Hash，周期任务用 Lua 刷写快照。关注派生数据依赖 Canal 将 MySQL binlog 投递到 Kafka。 |
| 可选扩展 | Elasticsearch 搜索与向量存储、IK 分词、DeepSeek 和 OpenAI 兼容模型、阿里云 OSS。学习配置把模型和 ES 指向本机不可用端口，关闭向量索引初始化。验证码由本地发送器写日志。 |

## 主链路与证据

| 链路 | 当前结论 |
| --- | --- |
| 认证 | 本机 HTTP 验证注册、Bearer、刷新令牌轮换和旧刷新令牌顺序重用拒绝。 |
| 关注 | 本机验证关注、取关、并发重新关注及 Outbox 回滚。Canal 关闭，`follower`、关系缓存和用户计数的事件更新尚未串起。 |
| 点赞 | 本机验证并发重复请求只改变一次位图状态；Kafka 计数消费组读到真实事件。 |
| Feed | 本机验证匿名分页、MySQL 回源与 Caffeine 命中；Redis 片段命中机制已读源码。 |
| 发布、搜索、AI | 草稿创建已验证。Feed 使用本地 SQL 发布态夹具。完整 OSS 发布、ES 索引及付费 AI 功能未运行。 |

## 后续优先级

1. 用 [部署文档](DEPLOYMENT.md) 在 Docker Engine 可用的机器跑 Compose 全栈，复核镜像启动、持久卷和停止重启。
2. 开启 Canal 后追踪 Outbox 到派生表的完整链路，重点验证 broker 确认、重复投递和关注/取关快速交替。
3. 扩展 Feed 实验到 Redis 片段层、真实分布和并发读。当前基线只支持解释这台机器上的冷、热读差异。
