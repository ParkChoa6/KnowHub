# 实测报告

## 2026-11-30 本地故障修复

Windows 原生环境中，Java API 和前端仍在监听，但 MySQL `13306`、Redis `16379` 和 Kafka `19092` 均无监听进程。Feed 在读取 Redis 缓存版本时超时，密码登录在查询 MySQL 用户时遇到连接异常，计数消费者持续与 Kafka 断连。依赖最初退出的原因仍待确认。

使用现有数据目录启动三项依赖。首页和登录随即恢复，计数接口仍因 Redisson 尝试写入已关闭的连接返回 HTTP 500。重启 Java API 后，等待 Kafka 为 `counter-agg` 分配 `counter-events` 分区，再复跑计数验证。移动端将应用网格对齐到首行，避免短页面的多余高度摊到导航与正文之间。

| 验证项 | 修复后结果 |
| --- | --- |
| 健康检查 | Java API 返回 `UP` |
| 首页与查询 | 主站浏览器和同源接口均验证首页 12 条、第二页 2 条，第二页无后续内容。`Redis` 关键词搜索返回 3 条，公开知文详情可读 |
| 登录 | 现有测试账号使用密码登录成功，`/auth/me` 返回的账户与登录响应一致 |
| 点赞与收藏 | 独立草稿的两项计数均从 0 增至 1，取消后均回到 0。`counter-agg` 位点从 33 到 37，积压为 0 |
| 移动端 | 搜索页在 390 × 844 像素视口中，导航与正文间距从约 199 像素降至 12 像素。页面无横向溢出 |

前端 TypeScript 和 Vite 构建通过。验证草稿已软删除，测试会话已登出。 [脱敏复测记录](evidence/local-recovery-20261130.json)

## 社区前端接入验收

2026-11-25 在本机使用构建后的 React 前端和 Java 后端。Maven 32 个测试全部通过，TypeScript 编译和 Vite 构建通过，社区 Compose 配置通过解析校验。

| 入口 | 实测 |
| --- | --- |
| 浏览器 | 使用测试账号密码登录，打开示例知文，关注、点赞和收藏。通过创作页面发布 Markdown，跳转详情后正文正确，搜索和个人主页均可找到新帖。 |
| 同源 API | 测试注册、密码登录、修改资料、头像和配图上传、正文校验、发布与重试、匿名浏览和搜索、关注列表与计数。设置私密后，从 Feed 和搜索移除，文件与详情仅作者可读。 |
| Feed 回归 | 同一页首次从 MySQL 回源，待 Caffeine 过期后命中 Redis 片段。知文 ID 序列一致，最后一页恰好填满时两次均返回 `hasMore=false`。 |

原始验收记录见 [同源 HTTP](evidence/community-http-20261125.json) 和 [Feed 顺序与翻页](evidence/community-feed-20261125.json)。容器全栈运行仍需 Docker Engine，本次实际运行使用 Windows 原生服务。

实验日期 2026-11-25。上游基线 `aa2b50c`。本地 Windows 通过 Java 21.0.13.1、Maven 3.9.12、MySQL 8.0.45、Redis Windows 8.10.3 和 Kafka 4.2.2 运行 API。固定 12 条 SQL 发布态夹具，核心脚本每次注册独立账号。原始脱敏数据见 [HTTP 与 Feed 样本](evidence/core-feed-20261125.json) 和 [Kafka 异常后复测](evidence/core-after-kafka-error-20261125.json)。

| 检查 | 结果 |
| --- | --- |
| Maven 构建 | 启用隔离 Redis 测试，32 个测试通过，0 失败、0 错误、0 跳过。最初 JWT 测试因缺 PEM 失败，改用临时 RSA 对后通过。 |
| Compose | Compose v2.39.4 的 `config --quiet` 通过。主机缺 Docker Engine，容器未实际启动。 |
| API 与认证 | 真实 HTTP 健康检查返回 UP。匿名调用 `/me` 被拒绝；注册、Bearer 访问、刷新轮换、顺序重用拒绝全部通过。 |
| 关注 | 原版重复关注返回 true。修复后重复关注和重复取关无状态变化，已取消关系上 8 并发重新关注仅 1 次改变。更早的 Redis 3.2 fallback 在限流 Lua 遇到 TIME 后写命令时失败。 |
| Outbox 故障 | 在独立 MySQL 用仅匹配本次测试 UID 的触发器拒绝 Outbox 写入。HTTP 500 后关系行 0 条；移除触发器后重试成功，Outbox 创建事件 1 条。触发器已移除，临时 MySQL 配置已恢复。 |
| 点赞 | 同一账户、同一内容、8 并发，仅 1 次 `changed=true`。重复取消不再改变状态。 |
| Kafka 异常 | 无效 JSON 注入位点 2。默认错误处理在 1 次初试和 9 次重试后记录错误，随后又消费 2 条正常增量。消费组位点 5、主题末端 5、积压 0。本地无独立 DLQ。 |
| 重启 | 为加载修复版替换 API 进程，保留 MySQL、Redis、Kafka；恢复后健康检查与核心回归通过。整个 Compose 栈的停止与恢复仍待验证。 |
| Feed | 匿名分页顺序及 `hasMore` 正确。6 个页尺寸各测 1 次 DB 回源、10 次 Caffeine 命中，响应一致；日志用于确认路径。 |

## Feed 数据

| 路径 | 样本 | HTTP 往返中位数 |
| --- | ---: | ---: |
| MySQL 回源 | 6 | 21.867 ms |
| Caffeine 热读 | 60 | 4.216 ms |

使用同机回环 HTTP、匿名串行请求、首页、每页 3～8 条。包括客户端开销，冷热样本量不同，且存在 JVM 预热和偶发长尾。这个实验用于验证路径和建立本机基线。后续需要独立测 Redis 片段、并发吞吐和生产级容量。

## 故障实验复跑

在无业务数据的独立 `knowhub` MySQL 上，为测试用户提供本库 TRIGGER 权限。启用 binlog 时，创建触发器还需要实例管理员配合，可临时设置 `log_bin_trust_function_creators` 并在实验后恢复原值。运行 `scripts/check_follow_rollback.py` 前将测试账号密码置于进程环境的 `MYSQL_PWD`，并传入本地 mysql 客户端和应用日志的路径。使用本项目的专用 Kafka 主题执行坏消息实验，随后用核心脚本产生正常事件，再查 consumer group 当前位点、末端和日志。
