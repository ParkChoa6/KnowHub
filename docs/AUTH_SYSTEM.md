# 认证系统

1. **需求**　为注册、登录和重置密码提供验证码；登录后使用短期 Access Token 调用接口，Refresh Token 用于换发。
2. **架构**　Spring Security 的资源服务器校验 JWT 签名。业务层使用 BCrypt 编码密码，Redis 保存验证码及刷新令牌状态。
3. **数据**　`users` 对 phone/email 有唯一索引，`login_logs` 按用户及时间建复合索引。Redis `auth:code:{scene}:{identifier}` 是带 TTL 的 Hash，存验证码和尝试次数。`auth:rt:{uid}:{jti}` 带 TTL，值为 `1`。
4. **源码**　`src/main/java/com/tongji/auth/api/AuthController.java` 封装请求；`auth/service/AuthService.java` 的 `register`、`login`、`refresh` 组织业务；`auth/token/JwtService.java` 与 `auth/config/AuthConfiguration.java` 签发、解码并读取 RSA PEM。以下相对路径均以 `src/main/java/com/tongji/` 为根。
5. **调用链**　`POST /auth/send-code` → `VerificationService` → `RedisVerificationCodeStore` → `LoggingCodeSender`。注册校验协议与验证码，写用户、签发令牌并登记刷新白名单。刷新接口解码 JWT，检查 `token_type` 和白名单，撤销旧令牌并返回新令牌。业务 API 从 `@AuthenticationPrincipal Jwt` 提取身份。接口全路径加 `/api/v1`。
6. **选型**　RS256 将签发权与验签权交给不同密钥；15 分钟 Access Token 和 7 天 Refresh Token 将常用请求与长期会话拆开。白名单支持提前撤销刷新令牌。
7. **并发和异常**　数据库唯一索引兜底重复标识。现有刷新校验和撤销是不同的 Redis 操作，顺序重用已验证，并发原子性未建立。登出撤销的是刷新令牌，已发 Access Token 有自身过期时间。
8. **Java 基础**　过滤器链和 Controller 的边界，Bean Validation、DTO/Entity，BCrypt 工作因子，Spring 事务和数据库唯一约束。
9. **面试**　问「为何同时有两种 Token？」答「Access 短期频繁访问，Refresh 用于续期，Redis 能撤销续期权限。」问「有 Redis 就变成 Session 吗？」答「资源请求走 JWT 验签，刷新另有服务端状态。」
10. **实验**　对专用实例运行 `scripts/check_core.py`，查看匿名 `/me`、注册后 `/me`、换发和顺序重复刷新四项结果。另执行 `mvn -Dtest=JwtServiceTest test`，确认测试本身生成临时 RSA 对。
