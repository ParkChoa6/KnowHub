# Java 后端实习项目面试指南

## 90 秒项目介绍

知汇是我基于上游知光后端复现的技术知识分享社区。我在本地用 Java 21 跑通 MySQL、Redis 和 Kafka，为鉴权、关注、点赞、Feed 写了真实 HTTP 回归。我通过测试发现重复关注会重复写 Outbox，用 MySQL 唯一键锁定关系行并只对真实状态变更写事件；故障注入时验证了业务与 Outbox 同事务回滚。Feed 做了本机冷、热读对照。上游实现了 Canal、计数流水线和多级缓存，我可以说明它们的源码路径及这次验证覆盖到的位置。

## P0 面试问答

| 问题 | 参考答案 |
| --- | --- |
| Spring Boot、Spring MVC、MyBatis 各负责什么？ | Boot 通过配置和自动装配建立 DataSource、Web 容器等 Bean。MVC 从路由定位 Controller，绑定和校验请求，请求交给 Service。MyBatis 将 Mapper 接口方法和 XML SQL 绑定，并映射结果。 |
| 当 Outbox 写失败，为什么关注也回滚？ | 关注方法由 Spring 事务代理进入，两个 Mapper 使用同一个事务连接。数据库异常向外传播触发回滚。原代码吞掉异常，事务可能正常提交。 |
| 并发下为何不能先查是否关注再写？ | 两个请求可以都读到旧状态。唯一键原子约束冲突，写操作先锁定该关系，锁内按状态决定是否产生事件。 |
| `FOR UPDATE` 和普通 SELECT 有什么区别？ | 前者是锁定读，适合在同一事务中以当前行状态决定写操作。普通一致性读可以看到快照。锁范围与索引及隔离级别相关。 |
| 如何分析 Feed SQL 的索引？ | 看 WHERE 对 `status`、`visible` 的过滤及 `publish_time` 排序，用 EXPLAIN 看实际扫描、过滤和 filesort，构造足量且有代表性数据才讨论是否改索引。 |
| Redis 相比 MySQL 缓存的价值和代价？ | 缩短重复读取并分摊 DB 压力。数据可能过期，需区分公共值和用户态，还要处理缓存缺失、失效与高并发回源。 |
| Kafka offset 应何时提交？ | 当前计数消费者写入 Redis Hash 成功后确认。写成功但提交失败可能重复处理，Kafka 的生产者幂等无法自动覆盖消费端对外部存储的副作用。 |
| Java 本地 single-flight 如何工作？ | 用 ConcurrentHashMap 为同一键获取共享锁对象，在 synchronized 中二次检查缓存。进程间不共享 monitor，异常清理及等待者退出时序也需设计。 |

## P1/P2 追问

| 问题 | 参考答案 |
| --- | --- |
| Refresh Token 退出后 Access Token 如何处理？ | 此实现从 Redis 撤销 Refresh Token，现有 Access Token 靠自身有效期到期；不主张实时撤销全部访问令牌。 |
| 为什么点赞响应正确而总数可能延迟？ | 用户态直接读位图。总数来自 Kafka 增量和周期刷写，最终收敛依赖各环节正常。 |
| 你的 Kafka 故障测试证明了什么？ | 一条无效 JSON 的有限重试耗尽后，同一分区后续正常消息仍可消费。它没有验证 broker 长时间故障、Redis 宕机或业务补偿。 |
| 能称为三级缓存性能优化吗？ | 这次测的是既有实现的 MySQL 回源与 Caffeine 命中，并用日志交叉确认；没有把既有缓存设计认领为自己的改造。Redis 片段层另测。 |
| Canal 在本地跑了吗？ | 原生环境关闭了 Canal。本次验证了关注和 Outbox 同事务，以及独立的点赞 Kafka 链路；派生粉丝数据的 CDC 路径只读了源码。 |
| 你会如何进一步验证故障？ | 按输入异常、数据库写失败、消息写失败、消费端失败和重启分开注入。每次核对业务状态、Outbox、offset、缓存，保留能复现的结果。 |

按顺序读 [认证](AUTH_SYSTEM.md)、[关注](FOLLOW_SYSTEM.md)、[点赞](LIKE_SYSTEM.md)、[Feed](FEED_SYSTEM.md)。每个模块都从真实接口进到 Mapper、Redis 或消费者，再运行对应实验。
