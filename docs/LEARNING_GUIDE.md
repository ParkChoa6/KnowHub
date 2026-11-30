# KnowHub Java 后端学习手册

知汇是一个技术知识分享社区。用这份手册从页面操作追到 Java 源码、SQL、Redis 和 Kafka，再用实验回答面试里的并发与故障问题。源码以本地后端 `knowhub-local` 的 `118739f` 为基准，实测数字来自 2026-11-25 的本地记录。运行拓扑、上游来源和改造记录可继续查阅。 [架构说明](ARCHITECTURE.md) · [改造记录](CONTRIBUTIONS.md) · [实测报告](TEST_REPORT.md)

## 学习路线

| 阶段 | 时间参考 | 要完成的事 |
| --- | --- | --- |
| [建立全局认识](#1-系统全景与源码入口) | 第一天，30 分钟 | 画出浏览器、Java 服务、MySQL、Redis、Kafka 的关系，找到一个真实接口 |
| [关注](#2-关注事务与-outbox)与[认证](#3-注册登录与-jwt) | 第一天，约 90 分钟 | 写出关系状态转换，画出两种令牌的使用时机 |
| [点赞](#4-点赞redis-bitmap-与-kafka)与[发帖和首页](#5-发帖首页分页与缓存) | 第二天，约 2 小时 | 说清位图与汇总计数、首页分页与缓存版本 |
| [两次实操](#6-两次实验) | 每次约 45–60 分钟 | 复现并发关注和 Outbox 回滚，对照同一页的缓存命中与 MySQL 回源 |
| [模拟面试](#7-模拟面试与复盘) | 约 40 分钟 | 完成 90 秒项目介绍，回答并发、消息、缓存的追问，每个主要结论都能指出代码或结果 |

每节用同一个方法学。先在页面做一次操作，再找 Controller 和 Service，最后查看实际状态落在什么地方。读完合上源码，用自己的话复述「输入 → 决策 → 写入或读取 → 响应」，再解释一个失败场景。

## 1. 系统全景与源码入口

### 从页面找到 Java 接口

本地社区入口为 `http://127.0.0.1:18082/`，Java API 默认在 `18080`。React 请求同源的 `/api/*`，前端代理转发给 Java。Windows 原生部署的 API 日志通常位于后端目录下的 `.local/api.log`。部署和端口以实际启动配置为准。 [部署文档](DEPLOYMENT.md)

```mermaid
flowchart LR
    U["浏览器和社区页面"] --> P["前端代理 /api/*"]
    P --> S["Spring Security 与 Spring MVC"]
    S --> A["Controller"]
    A --> B["Service"]
    B --> M["MyBatis Mapper"]
    M --> D["MySQL 用户、知文、关注和 Outbox"]
    B --> R["Redis 验证码、令牌、位图和缓存"]
    B --> C["Caffeine 进程内缓存"]
    B --> F["本地磁盘 Markdown 和图片"]
    B -->|互动状态变化| K["Kafka counter-events"]
    K -->|异步消费| G["增量聚合与定时刷写"]
    G --> R
```

- **Spring Boot** 负责启动与装配。打开 `ZhiguangApplication` 和 `pom.xml`，可以确认启动入口、Java 21、Spring Boot 3.2.4 和 MyBatis、Kafka 等依赖。`knowhub` profile 负责本地运行配置。 [启动类](../src/main/java/com/tongji/ZhiguangApplication.java) · [Maven 依赖](../pom.xml) · [本地配置](../src/main/resources/application-knowhub.yml)
- **Spring Security 和 Spring MVC** 负责请求进入应用后的两段处理。Security 在过滤器链里解析 Bearer JWT。MVC 根据 HTTP 方法和路径找到 Controller，绑定 `@RequestParam`、`@PathVariable` 或 `@RequestBody`，再把请求交给业务代码。 [安全配置](../src/main/java/com/tongji/auth/config/SecurityConfig.java) · [关注接口](../src/main/java/com/tongji/relation/api/RelationController.java) · [点赞接口](../src/main/java/com/tongji/counter/api/ActionController.java)
- **Service 和 MyBatis** 负责业务决策和数据库访问。Service 决定何时写库、改缓存或发消息。MyBatis 用 Mapper 接口和 XML 中同名的语句绑定 SQL 与结果。以 `RelationMapper.insertFollowing` 为例，接口收 Java 参数，XML 负责执行 INSERT。 [Mapper 接口](../src/main/java/com/tongji/relation/mapper/RelationMapper.java) · [Mapper SQL](../src/main/resources/mapper/RelationMapper.xml)

第一遍认识四张表即可。`users` 保存账户与资料，`know_posts` 保存知文状态和正文引用，`following` 保存关注关系，`outbox` 保存待异步处理的业务事件。`follower` 是反向关系表，`login_logs` 是认证审计记录。 [数据库定义](../db/schema.sql)

### 第一次操作

打开浏览器开发者工具的 **Network**，刷新首页，过滤 `knowposts/feed`。记录请求方法、URL、页码和响应里的 `items`、`hasMore`。再从 `KnowPostController.feed` 找到 `KnowPostFeedServiceImpl.getPublicFeed`，试着指出哪一行进入 Mapper。后端可以用下面的只读请求检查。 [首页接口](../src/main/java/com/tongji/knowpost/api/KnowPostController.java) · [首页业务代码](../src/main/java/com/tongji/knowpost/service/impl/KnowPostFeedServiceImpl.java)

```powershell
Invoke-RestMethod 'http://127.0.0.1:18080/actuator/health'
Invoke-RestMethod 'http://127.0.0.1:18080/api/v1/knowposts/feed?page=1&size=2'
```

健康接口返回 `UP` 后，观察业务接口能否返回实际帖子。前端能打开但列表请求失败时，先在 Network 看 HTTP 状态，然后对照 Java 日志确认代理、认证和数据访问的位置。

## 2. 关注、事务与 Outbox

**学习目标**　用一次「关注某个作者」说明关系如何入库，重复请求如何处理，以及事件落库失败会发生什么。

### 请求怎么走

1. 在别人的知文详情或个人主页点击关注。在 Network 里找 `POST /api/v1/relation/follow?toUserId=…`。请求参数是目标用户，操作者由 `RelationController.follow` 从 JWT 提取。
2. `RelationServiceImpl.follow` 进入 Spring 的 `@Transactional` 方法。它先执行 Redis Lua 令牌桶，限流键为 `rl:follow:{uid}`。通过限流后，为本次插入尝试生成 ID。
3. `RelationMapper.insertFollowing` 按用户对做 UPSERT。`following.uk_from_to` 对 `(from_user_id, to_user_id)` 建唯一约束。SQL 使用 `ON DUPLICATE KEY UPDATE id=id`，遇到已有关系时保留原行，并在同一事务内对这对关系完成加锁和状态判定。
4. `findActiveFollowingIdForUpdate` 以 `FOR UPDATE` 读取有效关系。Service 用读到的 ID 和本次尝试的 ID 判断是否首次插入，已有取消行则用 `restoreFollowing` 恢复。
5. 发生状态变化时写 `FollowCreated` 到 `outbox`，和关系变更一起提交。取关走 `cancelFollowing`，条件是 `rel_status=1`，更新成功才写 `FollowCanceled`。序列化或 Outbox 写入异常向外传播时，关注事务会回滚。 [Controller](../src/main/java/com/tongji/relation/api/RelationController.java) · [Service](../src/main/java/com/tongji/relation/service/impl/RelationServiceImpl.java) · [关系 SQL](../src/main/resources/mapper/RelationMapper.xml) · [Outbox SQL](../src/main/resources/mapper/OutboxMapper.xml)

### 用同一对用户推演四种输入

假设甲关注乙，且通过限流。

| 请求前的状态 | 收到的请求 | 关系结果 | 返回值和对应事件 |
| --- | --- | --- | --- |
| 没有关系行 | 关注 | 插入 `rel_status=1` | `true`，写 `FollowCreated` |
| 已关注 | 再关注 | 原行保持 `rel_status=1` | `false`，无新事件 |
| 已关注 | 取关 | 改为 `rel_status=0` | `true`，写 `FollowCanceled` |
| 已取关且保留原行 | 再关注 | 原行恢复为 `rel_status=1` | `true`，写 `FollowCreated` |

单独看 HTTP `false` 时，还得结合状态和日志。关注的限流分支也会返回 `false`。查当前关系可以看 `GET /api/v1/relation/status?toUserId=…` 的 `following` 字段。 [关系接口](../src/main/java/com/tongji/relation/api/RelationController.java) · [关系服务](../src/main/java/com/tongji/relation/service/impl/RelationServiceImpl.java)

### 面试要能讲明白的三层保证

- **唯一键与锁定读。** 唯一键约束同一对用户只有一行。两个并发请求先后在同一个关系键上完成写入和判断，锁定读取得这一刻的有效关系。取关保留原行，所以已有行还要区分有效和已取消。
- **关注的幂等语义。** 重复提交关注时，最终仍然是已关注，事件只随真实状态变化增加。每一次响应可以不同，第一次变更是 `true`，重复请求是 `false`。
- **Outbox 的事务边界。** 业务行和事件行在同一个 MySQL 事务里写入。上游的后续路径是 MySQL binlog → Canal → Kafka → 关系消费者 → `follower`、Redis ZSet 与计数。本地关闭 Canal，页面的列表和关系计数读 `following`；实验覆盖关系落库、事件落库及回滚。 [关注设计与运行范围](FOLLOW_SYSTEM.md) · [Canal 桥接源码](../src/main/java/com/tongji/relation/outbox/CanalKafkaBridge.java)

**复述题**　甲已经取关乙，两个请求同时重新关注。先说第一个请求如何恢复旧行，再说另一个请求加锁后会读到什么，最后预测 `FollowCreated` 会增加几条。可以把两个事务画成左右两列。

## 3. 注册、登录与 JWT

**学习目标**　从你用过的验证码或密码登录进入源码，能解释 Redis 为什么既存验证码，也存刷新令牌状态。

### 按四个接口读

| 接口 | 源码中发生的事 | 可以观察什么 |
| --- | --- | --- |
| `POST /api/v1/auth/send-code` | 校验账号标识与场景，生成验证码，写带 TTL 的 Redis Hash。本地发送器将验证码写入 API 日志 | 请求里的 `scene`、响应给出的有效期 |
| `POST /api/v1/auth/register` | 检查协议与账号，核对验证码，生成用户，按需用 BCrypt 存密码哈希，再签发令牌对 | 注册响应有用户资料和令牌对，成功后可访问 `/api/v1/auth/me` |
| `POST /api/v1/auth/login` | 按邮箱或手机号查用户。密码分支使用 `PasswordEncoder.matches`，验证码分支校验 `LOGIN` 场景 | 登录成功后刷新令牌进入 Redis 白名单，登录结果写审计日志 |
| `POST /api/v1/auth/token/refresh` | 解码 JWT，检查 `token_type=refresh` 和白名单，签发新令牌对、撤销旧的刷新令牌并登记新的 | 既有回归验证过刷新轮换和旧令牌顺序重用被拒绝 |

源码阅读顺序为 `AuthController` → `AuthService` → `VerificationService` 或 `JwtService`。用户的手机号和邮箱各有唯一索引。认证流程主要接触两类 Redis 键。 [认证接口](../src/main/java/com/tongji/auth/api/AuthController.java) · [认证服务](../src/main/java/com/tongji/auth/service/AuthService.java) · [JWT 签发](../src/main/java/com/tongji/auth/token/JwtService.java) · [账户表定义](../db/schema.sql)

- `auth:code:{scene}:{identifier}` 保存验证码和尝试次数，默认 TTL 为 5 分钟。校验成功时会删键。注册里，验证码校验排在可选密码的业务校验之前，因此一次注册可能在验证码已使用后仍因后续校验失败。排查时把发送场景、账号和第一次提交的错误响应对应起来。 [验证码校验源码](../src/main/java/com/tongji/auth/verification/RedisVerificationCodeStore.java) · [验证码配置](../src/main/resources/application.yml)
- `auth:rt:{uid}:{jti}` 保存刷新白名单状态，值为 `1` 并带 TTL。默认 Access Token 为 15 分钟，Refresh Token 为 7 天。JWT 的 `sub` 保存用户 ID，`jti` 用于定位刷新令牌。登出撤销刷新白名单，已签发的 Access Token 按自身有效期到期。 [白名单源码](../src/main/java/com/tongji/auth/token/RedisRefreshTokenStore.java) · [认证模块](AUTH_SYSTEM.md)

### 实操与复述

1. 用自己的本地测试账号登录。Network 中先看 `/auth/login`，再看 `/auth/me` 或关注请求，指出哪次请求带了 `Authorization: Bearer …`。学习笔记记录字段名、HTTP 状态和结论即可。
2. 打开 `SecurityConfig` 和 `JwtService`，指出谁配置验签，谁签发令牌，Controller 从哪里得到当前用户 ID。用 BCrypt 的密码校验、RSA 的 JWT 签名与验证各举一个本项目调用点。 [Security 配置](../src/main/java/com/tongji/auth/config/SecurityConfig.java) · [RSA 和 BCrypt 配置](../src/main/java/com/tongji/auth/config/AuthConfiguration.java)
3. 面试如果问「JWT 做了无状态验签，为什么还有 Redis」，可以答「普通受保护请求由 Security 验签，刷新时额外查白名单，便于提前撤销续期权限。白名单检查、撤销和登记在源码里是分步调用，当前实测覆盖顺序轮换。」 [JWT 单元测试](../src/test/java/com/tongji/auth/token/JwtServiceTest.java) · [HTTP 实测](TEST_REPORT.md)

## 4. 点赞、Redis Bitmap 与 Kafka

**学习目标**　把「我是否点过赞」和「这篇帖子累计有几个赞」追到各自的存储位置，能推演重复请求和消费延迟。

### 同一条点赞请求的前半段

点击知文卡片上的点赞，前端发 `POST /api/v1/action/like`，请求体有 `entityType=knowpost` 和 `entityId`，用户 ID 来自 JWT。`ActionController.like` 调用 `CounterServiceImpl.like`，最终进入 `toggle`。取消点赞使用 `POST /api/v1/action/unlike`，收藏和取消收藏走同样的位图逻辑。 [互动接口](../src/main/java/com/tongji/counter/api/ActionController.java) · [位图服务与 Lua](../src/main/java/com/tongji/counter/service/impl/CounterServiceImpl.java)

位图键是 `bm:{metric}:{entityType}:{entityId}:{chunk}`。每个分片 32,768 位。以示例用户 ID `32770` 为例，整数除法得 `chunk=1`，取余得 `bit=2`。如果知文 ID 为 `999`，点赞状态存在 `bm:like:knowpost:999:1` 的位偏移 `2`。 [分片计算](../src/main/java/com/tongji/counter/schema/BitmapShard.java) · [计数键名](../src/main/java/com/tongji/counter/schema/CounterKeys.java)

| 操作 | Lua 判定 | 接口观察 |
| --- | --- | --- |
| 第一次点赞 | `GETBIT` 读到 0，`SETBIT` 置 1，脚本返回 1 | `changed=true, liked=true` |
| 重复点赞 | 读到 1，保持原位，脚本返回 0 | `changed=false, liked=true` |
| 取消点赞 | 读到 1，置 0，脚本返回 1 | `changed=true, liked=false` |

Lua 在 Redis 内一次执行判定和更新，并发请求不能插入这段查改之间。Java 收到状态变化才计算并发布增量，点赞为 `+1`，取消为 `-1`。思考一下，如果把两个 Redis 调用拆开，两个线程都读取 0 后会各自作出什么决定？

### Kafka 与汇总计数的后半段

```text
Redis 位图产生真实变化
  → CounterEventProducer 向 counter-events 发送增量
  → CounterAggregationConsumer 以 counter-agg 消费
  → 写 Redis agg:{schema}:{entityType}:{entityId} 的增量 Hash
  → 成功时确认消息位点
  → 定时任务用 Lua 把增量合入 cnt:{schema}:{entityType}:{entityId} 快照
```

状态来自位图，汇总计数经过异步聚合，所以状态能先变，计数随后才更新。生产者调用 `send(topic, payload)` 异步发送，位图写入、发送和消费端的 Redis 写入各有自己的失败边界。解释重复投递时，要考虑写增量成功但位点未确认的窗口。当前实测覆盖同人同文 8 路并发仅一次状态变更，以及一条坏 JSON 经过有限重试后，后续正常增量仍被消费。 [生产者](../src/main/java/com/tongji/counter/event/CounterEventProducer.java) · [消费者](../src/main/java/com/tongji/counter/event/CounterAggregationConsumer.java) · [计数实测](TEST_REPORT.md)

**复述题**　接口已经返回 `liked=true`，为什么此时总数还可能是旧值？从响应所读的位图、消费者读到消息的时机、定时刷写三处解释。然后在页面实际做一次点赞和取消，对照 Network 中的两个动作接口。 [点赞模块](LIKE_SYSTEM.md)

## 5. 发帖、首页分页与缓存

**学习目标**　用一篇知文把写路径和读路径连起来，理解首页 Feed 其实是公开帖子分页列表，工程问题集中在分页边界、共享缓存和发布后的可见性。

### 写路径从草稿到可见

在本地社区用「发布知文」新建一篇测试帖，观察下面几步。 [知文接口](../src/main/java/com/tongji/knowpost/api/KnowPostController.java) · [知文服务](../src/main/java/com/tongji/knowpost/service/impl/KnowPostServiceImpl.java)

1. `POST /api/v1/knowposts/drafts` 创建 `draft` 行，获得知文 ID。
2. `POST /api/v1/storage/presign` 获得上传地址，该地址在本地指向 Java 的文件接口。前端用 `PUT` 上传 Markdown，再提交 `POST /api/v1/knowposts/{id}/content/confirm`，后端按本地配置校验文件并记录正文引用。
3. `PATCH /api/v1/knowposts/{id}` 写标题、摘要等元数据。`POST /api/v1/knowposts/{id}/publish` 将本人具备标题、正文引用的草稿改为 `published`，并设置发布时间。已发布的本人知文再次提交发布时，Service 有提前返回分支。
4. 发布事务提交后，`refreshFeedsAfterCommit` 推进 Redis 中的 `feed:version:public` 和作者的 `feed:version:mine:{uid}`。下一次读取用新版本组成缓存键。原来的条目按各自 TTL 过期。 [本地文件接口](../src/main/java/com/tongji/storage/api/LocalObjectController.java) · [发布 SQL](../src/main/resources/mapper/KnowPostMapper.xml) · [缓存版本键](../src/main/java/com/tongji/knowpost/service/FeedCacheVersion.java)

### 读路径从分页参数到返回列表

首页请求 `GET /api/v1/knowposts/feed?page=1&size=12`。SQL 筛选 `status='published' AND visible='public'`，连接 `users` 取作者信息，按 `publish_time DESC, id DESC` 排序。Feed 规定展示什么内容及其顺序，分页规定每次加载多少。第二页、每页 12 条时，`OFFSET=12`，`LIMIT=13`，第 13 条只用于判断 `hasMore`。最后一页恰好填满也可以正确返回 `false`。 [Feed Controller](../src/main/java/com/tongji/knowpost/api/KnowPostController.java) · [分页 SQL](../src/main/resources/mapper/KnowPostMapper.xml)

| 读路径 | 主要数据和条件 | API 日志 |
| --- | --- | --- |
| Caffeine | 进程内缓存，按页码、尺寸和缓存版本定位页面，默认写入后 15 秒过期 | `source=local` |
| Redis 片段 | 列表键存有序知文 ID，另存 `hasMore` 和条目片段。`RPUSH` 保持 SQL 写入顺序 | `source=3tier`，锁内复查命中会出现 `source=3tier(after-flight)` |
| MySQL 回源 | 缓存缺失时按页查询，再把页面和片段写回缓存 | `source=db` |

每次先读 Redis 的版本键，再找 Caffeine。公共页键按分页和版本生成，返回时 `enrich` 按当前用户重算 `liked`、`faved`，匿名返回 `false`。Caffeine 命中可以省去列表的 MySQL 查询，版本和用户态仍要走各自的读路径。 [Feed 业务代码](../src/main/java/com/tongji/knowpost/service/impl/KnowPostFeedServiceImpl.java) · [Caffeine 配置](../src/main/java/com/tongji/cache/config/CacheConfig.java)

### 两个 Java 后端追问

- **同一页突然有很多请求，怎么减少重复回源？** `ConcurrentHashMap.computeIfAbsent` 为同一个片段键提供共享锁对象，进入 `synchronized` 后再检查 Redis。先行请求填好片段，后续等待者就有机会复用。这个锁属于当前 JVM，每个服务实例有自己的对象锁。并发强度与异常下的表现需要相应实验支持。 [Feed 模块](FEED_SYSTEM.md)
- **为什么缓存刷新放在事务提交之后？** 如果在数据库提交前就推进版本，另一个请求可能用新版本回源读到旧列表，并把旧列表填入新键。当前发布把刷新放在 `afterCommit`，Redis 版本更新异常会记录日志并依赖缓存过期。 [发布与提交回调源码](../src/main/java/com/tongji/knowpost/service/impl/KnowPostServiceImpl.java)

**复述题**　两人看同一页，只有甲点过其中一篇。哪部分可以共用，哪两个响应字段分别计算？再解释发新帖后，页码和尺寸一样为什么也会走到新缓存键。

## 6. 两次实验

下面的命令在 KnowHub **后端仓库根目录**运行。先完成部署预检。核心脚本会创建测试用户、关系和草稿，故障脚本还会建临时触发器，两者都使用独立实验实例。按部署说明准备 MySQL、Redis、Kafka、JWT 密钥和 API 日志，保留已有运行数据。 [部署步骤](DEPLOYMENT.md) · [故障实验权限与准备](TEST_REPORT.md#故障实验复跑)

### 实验 A　并发关注与 Outbox 回滚

**问题**　并发恢复同一条已取消关系时，有几次真实状态变更？事件插入失败时，数据库是否保留不完整的关注？

1. 阅读核心脚本 `check`。它注册两个独立测试账号，验证重复关注和取关，再用 8 个并发请求恢复同一条已取消关系。实验库先准备至少 3 条公开知文，满足脚本附带的首页检查。执行后查看 JSON 的 `core.follow` 和 `core.like`。

   ```powershell
   $run = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
   python -B scripts/check_core.py --log-file .local/api.log --output ".local/learning-core-$run.json"
   ```

2. 在独立 MySQL 中运行故障脚本。脚本默认要求 `knowhub` 库和同名账号，使用当前进程继承的 `MYSQL_PWD`，并要求 mysql 客户端和创建触发器的权限。`--api-port` 和 `--mysql-port` 对应同一实验环境的 API 与数据库，下面用原生部署的默认端口。

   ```powershell
   $mysqlClient = (Get-Command mysql.exe).Source
   python -B scripts/check_follow_rollback.py --mysql "$mysqlClient" --log-file .local/api.log
   ```

3. 写下三个判据。8 次并发恰有 1 次返回 `true`，Outbox 写失败后 HTTP 为 `500` 且本次关注行数为 0，撤除故障后重试成功且该用户对的 `FollowCreated` 有 1 条。脚本按本次测试用户注入失败，并在 `finally` 中移除触发器。对照历史记录时，把你的运行结果另存一份。 [核心回归脚本](../scripts/check_core.py) · [回滚脚本](../scripts/check_follow_rollback.py) · [既有核心结果](evidence/core-feed-20261125.json) · [故障实测](TEST_REPORT.md)

**实验验收**　用一两句话分别说明并发测试和回滚测试验证了什么。能指出前者用接口响应与关系状态断言，后者同时检查 HTTP、关系行和 Outbox 行。

### 实验 B　同一页的缓存命中与数据库回源

**问题**　相同的页码、尺寸和数据下，三条读取路径是否返回相同的帖子顺序与 `hasMore`？

1. 在专用实例选一个尚未请求过的 `page + size`，保持公开数据和缓存版本稳定。首次匿名请求后立即重复一次，再等待超过 Caffeine 的 15 秒默认 TTL，趁 Redis 片段有效时访问第三次。同一组请求避开 Redis 按小时分片的切换时刻。

   ```powershell
   $uri = 'http://127.0.0.1:18080/api/v1/knowposts/feed?page=1&size=7'
   $first = Invoke-RestMethod $uri
   $warm = Invoke-RestMethod $uri
   Start-Sleep -Seconds 17
   $again = Invoke-RestMethod $uri
   $first, $warm, $again | ForEach-Object {
       [pscustomobject]@{ ids = ($_.items.id -join ','); hasMore = $_.hasMore }
   }
   Get-Content .local/api.log -Tail 80 | Select-String 'feed.public source=.*page=1 size=7'
   ```

2. 按日志认定读取来源。期望依次看到 `db`、`local`、`3tier`，并记录相同的 ID 顺序及 `hasMore`。如果第一次已命中 Redis 或 Caffeine，说明这组参数已被访问，换一组未使用的页尺寸再测。验证末页时可选择帖子数量恰好等于页大小的固定夹具，核对两条路径都为 `hasMore=false`。 [Feed 用例与数据](evidence/community-feed-20261125.json)
3. 如果要复做延迟对照，使用独立冷缓存、固定的 12 条 [SQL 夹具](../deploy/feed-fixture.sql) 和一个新的证据文件。脚本对 6 个页尺寸各做 1 次 MySQL 回源与 10 次 Caffeine 热读，用日志检查路径，并比较同尺寸响应。

   ```powershell
   $run = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
   python -B scripts/check_core.py --log-file .local/api.log --feed-baseline --output ".local/learning-feed-$run.json"
   ```

2026-11-25 的对照记录为 MySQL 回源 6 次，中位 HTTP 往返 21.867 ms。Caffeine 热读 60 次，中位 HTTP 往返 4.216 ms。样本来自同一台机器、回环 HTTP、串行请求和固定小夹具，上述口径适合解释本机的冷、热读路径。另一次 Redis 片段回归记录的是响应顺序和 `hasMore`。 [性能原始样本](evidence/core-feed-20261125.json) · [统计口径](TEST_REPORT.md#feed-数据)

**实验验收**　能给出同一组请求的来源日志、知文 ID 序列和 `hasMore`，并说清实验是验证响应一致性，还是比较已知路径的延迟。

## 7. 模拟面试与复盘

### 90 秒项目介绍怎么准备

前 15 秒介绍业务和运行方式，说明 KnowHub 是基于上游知光复现的技术社区，本地跑通了 Java API、MySQL、Redis、Kafka 和社区前端。接下来的 45 秒讲关注改造，从「重复请求会重复生成事件」讲到唯一键、锁定读和事务。最后用 30 秒说清楚 8 路并发、Outbox 回滚和 Feed 缓存对照的结果。练习时以实际源码和自己的复跑经历组织经历表述。 [提交与改造记录](CONTRIBUTIONS.md) · [面试指南](INTERVIEW_GUIDE.md)

| 追问 | 参考答法 |
| --- | --- |
| Spring Boot、Spring MVC、MyBatis 在这个项目里分别做什么？ | Boot 装配应用。MVC 绑定请求，调用 Controller。MyBatis 把 Mapper 方法映射到 SQL，例如 `RelationMapper.insertFollowing`。 |
| 为什么关注需要唯一索引和锁定读？ | 索引保证同一用户对只有一行。取关保留旧行，所以写入后的锁定读用于判断是新插入、恢复旧行还是已有关注，进而决定是否写事件。 |
| 为什么 Outbox 报错会让关系也回滚？ | 关注由 Spring 事务代理进入，同库的关系和事件写入参与同一事务。写事件异常向外传播，事务回滚。 |
| Kafka 参与了本地关注演示吗？ | 本地关注写 MySQL 关系和 Outbox，Canal 关闭时页面直接读关系主表。本地实际 Kafka 测试在点赞计数这条链路，覆盖消息消费和坏消息后的后续消费。 |
| 点赞并发和 Feed 并发用的是同一把锁吗？ | 点赞查改由 Redis Lua 一次执行，关注并发依靠 MySQL 关系键，Feed 同页缺失由 JVM 对象锁和缓存复查减少重复回源。三个机制作用在不同存储和执行范围。 |
| 为什么 Feed 多取一条？ | 页大小为 12 时取最多 13 条。超过 12 条就有下一页。查询上限若是 12，拿到 12 条有两种可能，恰好到末尾或还有下一页。 |
| 缓存实验怎么证明走了正确的路径？ | 固定页码、页大小和数据，先用来源日志确认路径，再对照 ID 顺序和 `hasMore`。比较延迟时同时给出本机环境、样本量和请求方式。 |

### 学完后的自测

- [ ] 合上文档，画出系统图，口述一次关注从页面到数据库的过程。
- [ ] 能在代码中找到一次普通请求的 JWT 解析处、一次关系事务的入口和一次 MyBatis 的 SQL 映射。
- [ ] 写出 `following`、`outbox`、点赞 Bitmap、Kafka 消费位点和 Feed 缓存分别记录什么。
- [ ] 对照资料复做两次实验，自己保留一份结果。每份记录包含输入、观察到的日志或响应、结果和适用范围。
- [ ] 90 秒讲完项目，再用 3 分钟讲透一个并发或异常场景，并能指出你实际参与的改造与验证。

建议把第一个复盘写成四行。「我操作了什么」「源码走过哪些方法」「哪个状态发生了变化」「哪项记录能证明」。第一份就写本地的关注与取关。
