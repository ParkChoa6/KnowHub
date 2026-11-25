# 用户关系与 Outbox

1. **需求**　关注、取关、查询关系和列表。重复提交只在关系确实变化时生成事件。
2. **架构**　`following` 保存写侧状态；`outbox` 与写侧同事务。Canal 读取 binlog，Kafka 将事件分发给关系消费者，维护反向表和派生缓存。
3. **数据**　`following.uk_from_to` 约束同一有向关系；`rel_status` 为逻辑状态，并有按发起人、创建时间的索引。`follower` 反向唯一键。`outbox` 有事件类型、聚合 ID 和 JSON payload。Redis `rl:follow:{uid}` 为限流 Hash，`uf:flws:{uid}` 和 `uf:fans:{uid}` 为 ZSet，`dedup:rel:{type}:{from}:{to}:{id}` 为去重标记。
4. **源码**　`src/main/java/com/tongji/relation/api/RelationController.java`；同模块 `service/impl/RelationServiceImpl.java` 的 `follow`、`unfollow`、`relationStatus`；`src/main/resources/mapper/RelationMapper.xml`；`relation/outbox/CanalKafkaBridge.java`、`CanalOutboxConsumer.java` 与 `relation/processor/RelationEventProcessor.java`。
5. **调用链**　`POST /api/v1/relation/follow` → 提取 UID → Redis Lua 令牌桶 → MySQL 唯一键 UPSERT 并锁定该对关系 → 读取当前行并决定插入、恢复或忽略 → 有变更时写 Outbox → 提交。开启 Canal 时才继续到 binlog、Kafka、粉丝表、ZSet 和用户计数。状态接口读 MySQL，列表读路径可经 Caffeine 和 Redis 回填。
6. **选型**　唯一键约束并发写入；同库事务解决关系状态和事件落表的原子性；反向表与缓存服务于不同查询方向。锁定读不依赖 Connector/J 对重复 UPSERT 返回的行数。
7. **并发和异常**　实测 8 路并发恢复仅一次改状态。Outbox 插入失败使关系行回滚。桥接代码提交 Canal batch 前没有等待所有 Kafka send future；派生消费还有逐步更新和有限 TTL 去重等边界，未验证端到端可靠交付。
8. **Java 基础**　Spring AOP 事务代理、非受检异常回滚、InnoDB 唯一索引冲突、当前读、JDBC 影响行数、Kafka Consumer Group。
9. **面试**　问「直接双写 Kafka 与 DB 有什么问题？」答「两套存储各自提交，失败可能只成功一边；Outbox 将事件先与业务写在同一库事务。」问「Outbox 等于 exactly-once 吗？」答「只解决事件落库与业务变更的一致性，后续投递和消费还需独立处理确认及幂等。」
10. **实验**　运行核心回归，观察重复关注和并发重新关注。之后在独立 MySQL 用 `scripts/check_follow_rollback.py` 观察触发器模拟 Outbox 写失败时的 HTTP 500、零关系行和恢复后唯一 Outbox 记录。

本地社区关闭 Canal 时，列表和关系计数直接查询 `following`，对照页面即可确认关注、取消关注后的读写状态。Outbox 仍随关系写入，开启 Canal 的配置沿用派生表与缓存读路径。
