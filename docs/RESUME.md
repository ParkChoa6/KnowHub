# Java 后端实习简历项目文案

**知汇 KnowHub｜技术知识分享平台（基于知光复现与二次开发）**

**技术栈**　Java 21、Spring Boot、Spring MVC、MyBatis、MySQL、Redis、Kafka

- **部署与接口回归**　为知识社区后端补充本地配置、Compose 编排和健康检查，在 Windows 原生环境联调 MySQL、Redis、Kafka。编写 HTTP 自动化脚本验证 JWT 刷新、关注取关、并发点赞和 Feed 分页。
- **关注幂等与事务修复**　复现重复关注写入多条 Outbox 的问题，利用 MySQL 唯一索引和行锁串行化同一用户关系的写入，只在状态变更时生成事件。8 路并发重新关注仅 1 次生效；通过 Outbox 写失败注入验证业务回滚。
- **缓存与消息验证**　用固定夹具及应用日志对照 Feed 的 DB 回源和 Caffeine 命中，保存逐次请求耗时。注入无效 Kafka 消息后，通过消费位点与接口回归确认后续正常计数事件可消费。

一页版建议将本项目置于项目经历第一位，再选论文 RAG 或 EchoMind 中更贴岗位的一段。原项目链接与贡献边界见 [CONTRIBUTIONS.md](CONTRIBUTIONS.md)。面试讨论 Feed 时可结合报告讲清样本量和测试环境。
