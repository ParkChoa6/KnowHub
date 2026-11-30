<p align="center">
  <img src="docs/assets/knowhub-hero.png" alt="知汇 KnowHub · 技术知识分享社区" width="100%">
</p>
<p align="center">
  <img src="docs/assets/knowhub-stack.png" alt="Java 21、Spring Boot 3.2、MyBatis、MySQL、Redis、Kafka、Caffeine、React + Vite" width="100%">
</p>

<p align="center">
  <a href="#运行展示">运行展示</a> ·
  <a href="#核心能力">核心能力</a> ·
  <a href="#核心链路">核心链路</a> ·
  <a href="#验证结果">验证结果</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#文档导航">文档导航</a>
</p>

**知汇 KnowHub** 是一个技术知识分享社区。访客可以浏览和搜索公开知文，登录后可以用 Markdown 发布内容、关注作者、点赞和收藏。

## 运行展示

以下页面截自 2026 年 11 月 30 日运行的知汇本地站点。以 `Redis` 为关键词搜索，可从结果卡片打开对应的 Markdown 知文。

![知汇真实搜索页面，Redis 查询返回三篇知文](docs/assets/knowhub-live-search.jpg)

<details>
<summary>查看首页和知文详情的实机截图</summary>

**首页知文列表**

![知汇真实首页的知文卡片，左侧为主导航，底部提供分页](docs/assets/knowhub-live-home.jpg)

**知文详情**

![知汇真实知文详情页，展示作者、标签、互动入口和 Markdown 正文](docs/assets/knowhub-live-detail.jpg)

</details>

## 核心能力

| 能力 | 当前实现 | 源码入口 |
| --- | --- | --- |
| 注册与登录 | Spring Security 验证 JWT，Redis 存储验证码和刷新令牌白名单。支持密码或验证码登录 | [AuthService](src/main/java/com/tongji/auth/service/AuthService.java) |
| 发布与搜索 | 草稿、上传正文、确认内容、提交发布。`knowhub` 配置将文件写入本地磁盘，通过 MySQL 搜索公开知文 | [发布服务](src/main/java/com/tongji/knowpost/service/impl/KnowPostServiceImpl.java) · [知文 SQL](src/main/resources/mapper/KnowPostMapper.xml) |
| 关注与取关 | 按用户对的唯一键加锁。关系状态变化时，业务行和 Outbox 事件同事务写入 | [RelationServiceImpl](src/main/java/com/tongji/relation/service/impl/RelationServiceImpl.java) |
| 点赞与收藏 | Redis 分片 Bitmap 与 Lua 管理当前用户状态。有效变更发 Kafka 增量，由消费者聚合计数 | [CounterServiceImpl](src/main/java/com/tongji/counter/service/impl/CounterServiceImpl.java) · [计数消费者](src/main/java/com/tongji/counter/event/CounterAggregationConsumer.java) |
| 首页 Feed | 公开知文按发布时间倒序分页，经 Caffeine、Redis 片段与 MySQL 读取，再补用户的点赞和收藏状态 | [KnowPostFeedServiceImpl](src/main/java/com/tongji/knowpost/service/impl/KnowPostFeedServiceImpl.java) |

## 分层架构

![知汇本地架构图，社区页面同源访问 Spring Boot API，业务层依赖 MySQL、Redis、Caffeine、Kafka 和本地文件](docs/assets/knowhub-architecture.png)

本地配置从 MySQL 关注主表读取关系列表与计数。点赞与收藏的状态变化通过 Kafka 传递增量，由消费者聚合到 Redis。 [系统架构](docs/ARCHITECTURE.md) · [关注模块](docs/FOLLOW_SYSTEM.md)

## 核心链路

![关注接口调用链，从 JWT 和 Redis 限流，到 MySQL 锁定关系、事务内写 Outbox，再返回结果](docs/assets/knowhub-follow-flow.png)

以关注作者为例，Java 从 JWT 取操作者 ID，Redis Lua 完成限流，再用 MySQL 唯一键和 `FOR UPDATE` 确认最新关系状态。已关注的重复请求保持原状态，首次关注或恢复关系才写 `FollowCreated`。Outbox 写失败时，关系更新随事务回滚。 [接口入口](src/main/java/com/tongji/relation/api/RelationController.java) · [关系 SQL](src/main/resources/mapper/RelationMapper.xml)

## 验证结果

| 验证项 | 实测结果 |
| --- | --- |
| 真实站点 | 11 月 30 日验证 Java API 健康检查为 `UP`、首页两页分别返回 12 条和 2 条、末页无后续内容，关键词搜索、公开详情和密码登录均通过 |
| 点赞与收藏 | 11 月 30 日在独立草稿上验证两项计数均从 0 到 1，取消后回到 0。Kafka 消费位点推进 4 条，积压为 0 |
| 移动布局 | 11 月 30 日在 390 像素宽的视口验证搜索页，导航与正文间距从约 199 像素缩至 12 像素，页面无横向溢出 |
| 关注事务 | 11 月 25 日的 8 路并发重新关注仅 1 次生效。模拟 Outbox 写失败后返回 HTTP 500，关注记录随事务回滚 |
| 分页缓存 | 11 月 25 日对照 MySQL 回源与 Redis 片段，知文 ID 顺序一致。最后一页恰好填满时两条路径均返回 `hasMore=false` |
| 自动化构建 | 11 月 25 日 Maven 32 项测试通过。11 月 30 日 TypeScript 检查与 Vite 构建通过 |

测试环境、用例与可重复执行的步骤见实测报告。 [实测报告](docs/TEST_REPORT.md) · [11 月 30 日主站复测记录](docs/evidence/local-recovery-20261130.json) · [Feed 缓存样本](docs/evidence/community-feed-20261125.json)

## 快速开始

克隆 `KnowHub` 后端和 `KnowHub-web` 前端到同一父目录。

```shell
git clone https://github.com/ParkChoa6/KnowHub.git
git clone https://github.com/ParkChoa6/KnowHub-web.git
```

先按部署文档准备 Java 21、MySQL、Redis、Kafka 和本地 JWT 密钥，并启动 Java API。 [完整部署步骤](docs/DEPLOYMENT.md)

在 `KnowHub-web` 目录启动前端。

```powershell
npm.cmd ci
npm.cmd run build
npm.cmd run preview
```

| 服务 | 本地地址 |
| --- | --- |
| 社区页面 | [127.0.0.1:18082](http://127.0.0.1:18082/) |
| Java API 健康检查 | [127.0.0.1:18080/actuator/health](http://127.0.0.1:18080/actuator/health) |

业务联调在 Windows 原生服务上完成。Compose 编排已通过配置解析校验。 [Compose 文件](compose.yml)

## 仓库结构

```text
KnowHub/
├── src/main/java/com/tongji/    认证、关注、知文、计数及存储
├── src/main/resources/          运行配置、MyBatis Mapper 与 Redis Lua
├── db/schema.sql               MySQL 表结构
├── scripts/                    本地初始化、示例数据与 HTTP 回归
├── docs/                       部署、源码手册和实测证据
└── compose.yml                 本地服务编排

KnowHub-web/                    相邻的 React 社区前端工作区
```

## 文档导航

| 文档 | 适合查阅 |
| --- | --- |
| [Java 后端学习手册](docs/LEARNING_GUIDE.md) | 从页面操作追到源码，复做关注事务与 Feed 缓存实验 |
| [本地部署](docs/DEPLOYMENT.md) | 环境变量、启动命令、示例数据与日志 |
| [实测报告](docs/TEST_REPORT.md) | 实际运行范围、用例与原始结果 |
| [面试指南](docs/INTERVIEW_GUIDE.md) | 项目介绍、并发、事务、消息与缓存追问 |

[贡献记录与授权](docs/CONTRIBUTIONS.md)
