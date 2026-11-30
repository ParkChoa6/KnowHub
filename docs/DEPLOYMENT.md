# 本地部署

## 启动社区前端与后端

将 [KnowHub 后端](https://github.com/ParkChoa6/KnowHub) 和 [KnowHub-web 前端](https://github.com/ParkChoa6/KnowHub-web) 克隆到同一父目录。完整社区入口为 `http://127.0.0.1:18082/`，Spring Boot API 默认为 `18080`。前端沿用上游 React 页面，通过同源 `/api/*` 代理调用接口。上传文件写入本地磁盘，搜索查询公开的 MySQL 标题、摘要和标签。

**Docker Compose**（两个工作区位于同一父目录）

```powershell
pwsh -File scripts/init-local.ps1
docker compose --profile community config --quiet
docker compose --profile community up -d --build --wait
python -B scripts/seed_community.py
```

API 和社区入口都只映射到回环地址，容器上传文件位于 `upload-data` 数据卷。可以通过 `KNOWHUB_FRONTEND_DIR` 配置其他本地前端目录。

**Windows 原生**（先按下文启动 MySQL、Redis、Kafka 与 Java API）

```powershell
cd ../KnowHub-web
npm.cmd ci
npm.cmd run build
npm.cmd run preview
```

前端从 `.env.example` 所列变量读取代理目标和端口。原生上传缺省路径为后端的 `.local/uploads`。注册的验证码由本地发送器写入后端日志，已注册用户可以用密码登录。如需重跑网页代理验收，在后端目录执行：

```powershell
python -B scripts/check_community.py --api-log .local/api.log --output .local/community-http.json --credentials-output .local/community-login.json
```

验收脚本创建隔离测试账号和测试知文，指定的账号文件留在 `.local`，不包含在提交中。

### 示例知文和本地验证码

新库初始化后可运行 `python -B scripts/seed_community.py --api-log .local/api.log` 发布本地示例。脚本通过 Java API 创建草稿、上传 Markdown 和发布，并跳过已存在的同名示例。已有旧占位帖的实验库可加 `--retire-legacy`，通过原作者身份下架已确认的空正文夹具。

前端注册页输入邮箱或手机号，点「获取验证码」。查看 API 日志中对应账号的 `scene=REGISTER` 行，复制 `code=` 后的六位数字。验证码默认有效期为 5 分钟。

```powershell
Get-Content -LiteralPath .local/api.log -Tail 40 -Wait | Select-String 'scene=REGISTER'
# Docker Compose 部署使用容器日志
docker compose logs -f api | Select-String 'scene=REGISTER'
```

## 单独启动后端

推荐 Docker Engine 与 Docker Compose v2。另需 PowerShell、OpenSSL（生成 RSA 密钥）和 Python 3（验证 HTTP）。Compose 使用 MySQL 8.0、Redis 7.4、Kafka 3.9.1 KRaft，镜像内用 JDK 21 和 Maven 构建。所有业务依赖位于 Compose 内部网络，主机只开放 API 的 `127.0.0.1:18080`。创建示例通过本地发布脚本完成。

```powershell
pwsh -File scripts/init-local.ps1
docker compose config --quiet
docker compose up -d --build --wait
Invoke-RestMethod http://127.0.0.1:18080/actuator/health
python -B scripts/seed_community.py --base http://127.0.0.1:18080
python -B scripts/check_core.py --output .local/core-result.json
```

第一次用新的测试库和缓存运行时，可在发布示例后加 `--feed-baseline` 并使用一个新的输出文件名。脚本要求在日志中看到 6 个尺寸各一次 DB 回源和随后十次本地命中。数据库初始化脚本仅在 MySQL 数据卷第一次建立时执行。`deploy/feed-fixture.sql` 保留用于复现之前的夹具实验。

```powershell
docker compose ps
docker compose logs --tail 100 api
docker compose restart api
Invoke-RestMethod http://127.0.0.1:18080/actuator/health
docker compose stop
docker compose start
```

`docker compose down` 移除容器和网络并保留数据卷。`.env.example` 列出变量，初始化脚本生成的密码和 JWT 密钥分别保存在忽略的 `.env` 与 `.local/keys`。原版 README 指向的 `DOCKER_DEPLOY.md` 在本次上游基线中缺失。使用本地 profile 时不用阿里云或模型凭据。原有开发验证码发送器输出明文，日志只用于本机隔离实验，汇总文件仅保存脱敏结果。

## Windows 原生复现

本机验证使用 Java 21.0.13.1、Maven 3.9.12、MySQL 8.0.45、Redis Windows 社区构建 8.10.3、Kafka 4.2.2。将 MySQL、Redis、Kafka 分别绑定回环端口 13306、16379、19092。为 MySQL 创建专用 `knowhub` 库和账号，依次导入上述两个 SQL 文件。Kafka 使用单节点 KRaft、内部主题复制因子 1。若 MySQL 的启动参数无法识别中文目录，可将专用数据目录临时映射到 ASCII 驱动器路径。

```powershell
mvn -s deploy/maven-settings.xml '-Dcounter.test.redis.port=16379' package
# 从 .env 读取 MYSQL_PASSWORD 到当前进程环境，避免写到命令参数。
$env:MYSQL_PASSWORD = (ConvertFrom-StringData (Get-Content .env -Raw)).MYSQL_PASSWORD
$env:MYSQL_HOST = '127.0.0.1'
$env:MYSQL_PORT = '13306'
$env:MYSQL_DATABASE = 'knowhub'
$env:MYSQL_USER = 'knowhub'
$env:REDIS_HOST = '127.0.0.1'
$env:REDIS_PORT = '16379'
$env:KAFKA_BOOTSTRAP_SERVERS = '127.0.0.1:19092'
$env:JWT_PRIVATE_KEY = 'file:.local/keys/private.pem'
$env:JWT_PUBLIC_KEY = 'file:.local/keys/public.pem'
Copy-Item target/zhiguang-1.0-SNAPSHOT.jar .local/knowhub.jar
java -jar .local/knowhub.jar --spring.profiles.active=knowhub --server.address=127.0.0.1 --server.port=18080 --logging.file.name=.local/api.log
# 在另一终端运行
python -B scripts/check_core.py --log-file .local/api.log
```

如果实验 Redis 配置了密码，给 API 设置 `REDIS_PASSWORD`。用于 `counter.test.redis.port` 的上游测试会扫描专用 Redis 键，需使用独立、无密码实验实例。Windows 上运行复制出的 JAR，可避免 Java 进程锁住 Maven 的输出文件。Redis 3.2.100 实测在关注令牌桶 Lua 中拒绝 `TIME` 后的写操作，本次更换为较新 Redis。

## 启动排查

1. 先查 MySQL 应用账号、表是否存在，Redis `PING`，Kafka `kafka-topics --list`。
2. 检查 JWT 路径是否为运行环境可读的 `file:` URL，并且公私钥匹配。
3. 健康接口通过后再用核心脚本检查业务。Canal、ES、OSS 和 AI 未纳入学习配置的验收。
