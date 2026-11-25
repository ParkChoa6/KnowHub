# Feed 读路径与缓存

1. **需求**　公开首页可匿名分页，返回发布时间倒序的发布态知文；登录时叠加当前用户的点赞/收藏。
2. **架构**　首页先读本进程 Caffeine，再尝试 Redis 片段组装，失败则同键进入 single-flight 并回源 MySQL。源码也写 Redis 页面值供事件监听器定点更新，但公开首页主读路径在本次基线直接尝试片段。
3. **数据**　`know_posts` 按状态、可见性过滤，连 `users` 取作者信息。页面键为 `feed:public:{size}:{page}:v2:g{version}`。Redis `feed:public:ids:v2:g{version}:{size}:{hour}:{page}`、其 `:hasMore` 后缀键和 `feed:item:{id}` 保存片段。`feed:public:index:{id}:{hour}` 是反向索引。
4. **源码**　`src/main/java/com/tongji/knowpost/api/KnowPostController.java` 的 `feed`；同模块 `service/impl/KnowPostFeedServiceImpl.java` 的 `getPublicFeed`、`assembleFromCache`、`enrich`、`writeCaches`；`src/main/resources/mapper/KnowPostMapper.xml` 的 `listFeedPublic`；`knowpost/listener/FeedCacheInvalidationListener.java`。
5. **调用链**　`GET /api/v1/knowposts/feed` → 限制页码/页面大小 → Caffeine → Redis 列表、批量片段读取 → `ConcurrentHashMap.computeIfAbsent` 和 `synchronized` → 在锁内复查缓存 → MySQL 取 `size+1` → 写片段/本地值 → 叠加用户态并返回。
6. **选型**　本地缓存减少网络取值，片段跨页面复用，多处读取用批量 Redis 请求。使用 `RPUSH` 保持数据库顺序，ID 列表与 `hasMore` 使用相同 TTL。发布和可见性变更等数据库事务提交后推进缓存版本。
7. **并发和异常**　Single-flight 只覆盖本进程同键；异常路径没有 `finally` 清理，尚未验证在多实例或持续异常下的表现。公开查询按 `publish_time` 排序，需用 `EXPLAIN` 确认扫描量和排序，不以现有索引推断大数据量表现。
8. **Java 基础**　Caffeine 淘汰与 TTL，Java monitor、ConcurrentHashMap，缓存穿透/击穿/雪崩，InnoDB 组合索引、`LIMIT/OFFSET`，JVM 预热。
9. **面试**　问「为什么不直接缓存用户点赞状态？」答「公共页面诸多用户共享，在响应时按 UID 叠加用户态。」问「如何确认缓存命中没有改动顺序？」答「用日志定位同一页的 DB 回源和 Redis 片段命中，然后比较两次响应的知文 ID 序列。」
10. **实验**　使用空白专用缓存和 12 条夹具运行 `scripts/check_core.py --feed-baseline`。比较等尺寸先回源后热读，按 source 日志判定路径。进一步重启 API 保留 Redis 后立即复读，可研究 `source=3tier`，注意片段 TTL 和当前小时。
