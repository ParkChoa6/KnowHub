# 点赞、收藏与异步计数

1. **需求**　同一用户对同一内容的点赞/收藏应可撤回、重复操作无额外增量，同时显示汇总计数。
2. **架构**　用户行为事实由 Redis 位图保存，Kafka 传递增量，消费者聚合到 Redis Hash，定时任务用 Lua 合并计数快照。
3. **数据**　内容和作者来自 MySQL `know_posts`/ `users`；点赞请求写 Redis。`bm:{metric}:{type}:{id}:{chunk}` 为分片 Bitmap；`agg:{schema}:{type}:{id}` 是增量 Hash；`cnt:{schema}:{type}:{id}` 保留汇总快照。
4. **源码**　`src/main/java/com/tongji/counter/api/ActionController.java`、`CounterController.java`；同模块 `service/impl/CounterServiceImpl.java` 的 `toggle`、`getCounts`，`schema/BitmapShard.java`，`event/CounterEventProducer.java`、`CounterAggregationConsumer.java`；`src/main/resources/redis/flush-counter-field.lua`。
5. **调用链**　`POST /api/v1/action/like` → UID 和内容 ID → Lua 查位、必要时置位 → 状态变化才发事件 → Kafka `counter-events` → 消费端写 Hash 并确认 offset → 定时 Lua 刷快照。响应 `changed` 和 `liked` 对应动作与当前位图。
6. **选型**　Bitmap 节省密集布尔状态空间，分片控制单个大偏移造成的开销。Lua 原子化查改，Kafka 将增量流量与接口解耦并允许批量聚合。
7. **并发和异常**　8 路同人同文点赞实测仅一次置位。Bitmap 写和 Kafka send 是不同的操作，不能据此宣称消息精确一次。消费端 JSON 解析失败走错误处理；Redis 写失败分支与上下游重试仍需专门验证。
8. **Java 基础**　位运算/分片、异步 send future、Kafka offset、Spring Scheduler、Lettuce 客户端、Redis Lua 的原子执行边界。
9. **面试**　问「为什么不在 Java 里 GETBIT 再 SETBIT？」答「两个请求可能同时读到旧值；在一个 Redis Lua 脚本里判定和更新，只有真实变化发布增量。」问「用户态和汇总可能不一致吗？」答「可能，用户态即时读位图，聚合从消息到快照有延迟。」
10. **实验**　用核心脚本做并发点赞和重复取消；再观察 `counter-agg` 消费组与 `counter-events` 位点。使用隔离 Redis 参数运行 `CounterAggregationRedisTest`，理解 Lua 重复刷写为什么不重复折叠增量。
