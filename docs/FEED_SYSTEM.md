# Feed 读路径与缓存

1. **需求**　公开首页可匿名分页，返回发布时间倒序的发布态知文；登录时叠加当前用户的点赞/收藏。
2. **架构**　首页先读本进程 Caffeine，再尝试 Redis 片段组装，失败则同键进入 single-flight 并回源 MySQL。源码也写 Redis 页面值供事件监听器定点更新，但公开首页主读路径在本次基线直接尝试片段。
3. **数据**　`know_posts` 按状态、可见性过滤，连 `users` 取作者信息。`feed:public:{size}:{page}:v1` 是页面键；Redis `feed:public:ids:{size}:{hour}:{page}`、后缀 `:hasMore`、`feed:item:{id}` 保存片段；`feed:public:index:{id}:{hour}` 为反向索引。
4. **源码**　`src/main/java/com/tongji/knowpost/api/KnowPostController.java` 的 `feed`；同模块 `service/impl/KnowPostFeedServiceImpl.java` 的 `getPublicFeed`、`assembleFromCache`、`enrich`、`writeCaches`；`src/main/resources/mapper/KnowPostMapper.xml` 的 `listFeedPublic`；`knowpost/listener/FeedCacheInvalidationListener.java`。
5. **调用链**　`GET /api/v1/knowposts/feed` → 限制页码/页面大小 → Caffeine → Redis 列表、批量片段读取 → `ConcurrentHashMap.computeIfAbsent` 和 `synchronized` → 在锁内复查缓存 → MySQL 取 `size+1` → 写片段/本地值 → 叠加用户态并返回。
6. **选型**　本地缓存减少网络取值，片段跨页面复用；读多处用批量 Redis 请求。较短页面 TTL、片段 TTL 抖动和热门条目续期承担不同的过期需求。
7. **并发和异常**　Single-flight 只覆盖本进程同键；异常路径没有 `finally` 清理，尚未验证在多实例或持续异常下的表现。公开查询按 `publish_time` 排序，需用 `EXPLAIN` 确认扫描量和排序，不以现有索引推断大数据量表现。
8. **Java 基础**　Caffeine 淘汰与 TTL，Java monitor、ConcurrentHashMap，缓存穿透/击穿/雪崩，InnoDB 组合索引、`LIMIT/OFFSET`，JVM 预热。
9. **面试**　问「为什么不直接缓存用户点赞状态？」答「公共页面诸多用户共享，缓存用户态会污染跨用户读；响应时按 UID 叠加。」问「证明三级缓存都命中了吗？」答「本次日志确认 DB 和本地两条路径；Redis 片段需单独复跑确认。」
10. **实验**　使用空白专用缓存和 12 条夹具运行 `scripts/check_core.py --feed-baseline`。比较等尺寸先回源后热读，按 source 日志判定路径。进一步重启 API 保留 Redis 后立即复读，可研究 `source=3tier`，注意片段 TTL 和当前小时。
