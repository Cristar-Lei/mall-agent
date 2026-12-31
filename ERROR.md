# 常见问题与故障排查

本文记录 `my-mall` 初始化和日常开发中可能遇到的问题。每个条目按“现象、原因、解决方案、验证方式”组织，并包含本项目实际遇到过的报错。

开始排查前先执行：

```text
make ps
make logs
make check
docker info
```

> 注意：`make reset` 会删除容器和本地 MySQL 数据卷。除非明确要清空本地 mock 数据，否则不要执行。

## 快速索引

| 现象 | 对应章节 |
| --- | --- |
| `failed to connect to the docker API` / `docker_engine` 不存在 | [Docker 引擎未启动](#docker-引擎未启动) |
| `auth.docker.io` IPv4 reset 或 IPv6 timeout | [Docker Hub 拉取超时](#docker-hub-拉取超时) |
| `config.json` access denied 警告 | [Docker 配置文件访问被拒绝](#docker-配置文件访问被拒绝) |
| `Bind for 0.0.0.0:3000 failed` | [端口被占用](#端口被占用) |
| `make: ! was unexpected at this time` | [Windows Make 使用错误 Shell 语法](#windows-make-使用错误-shell-语法) |
| PowerShell 禁止运行 `npm.ps1` | [PowerShell 阻止 npm 脚本](#powershell-阻止-npm-脚本) |
| `npm install` 卡住或 `ENOTCACHED` | [npm 安装卡住或缓存不完整](#npm-安装卡住或缓存不完整) |
| `/status` 某项显示离线 | [状态页显示服务离线](#状态页显示服务离线) |
| 根路径 Demo 空白或商品图片缺失 | [根路径 Demo 空白或商品图片缺失](#根路径-demo-空白或商品图片缺失) |
| Agent 在线但聊天返回 503 | [未完成模型配置](#未完成模型配置) |
| Mall 健康检查返回 503 | [Mall Service 无法连接 MySQL](#mall-service-无法连接-mysql) |
| 商品数量不是 3 | [数据库初始化或种子数据缺失](#数据库初始化或种子数据缺失) |
| Codex 导出缺少回答或找不到会话 | [Codex 导出问题](#codex-导出问题) |

## Docker 与 Docker Compose

### Docker 引擎未启动

**现象**

```text
failed to connect to the docker API at npipe:////./pipe/docker_engine
```

或：

```text
Cannot connect to the Docker daemon
```

**原因**

- Docker Desktop 客户端已安装，但 Docker Engine 尚未启动。
- Windows 的 Docker Desktop Service、WSL 2 或虚拟化不可用。
- 当前终端用户没有访问 Docker Desktop 服务的权限。

**解决方案**

1. 启动 Docker Desktop，并等待界面显示引擎已运行。
2. 在普通用户终端执行：

   ```powershell
   docker info
   ```

3. 如果仍失败，检查 Docker Desktop 的 Settings → Resources，确认 WSL/虚拟化后端正常；必要时重启 Docker Desktop 或电脑。
4. 如果当前终端受到沙箱或服务权限限制，改用本机正常登录用户的终端启动 Docker Desktop。

**验证方式**

`docker info --format '{{.ServerVersion}}'` 能输出版本号后，再执行 `make start`。

### Docker Hub 拉取超时

**现象**

```text
failed to solve: failed to fetch anonymous token:
Get "https://auth.docker.io/token?...":
dial tcp ...: connectex: A connection attempt failed
```

常见于：

```text
[web internal] load metadata for docker.io/library/node:24-alpine
```

同时其他正在构建的 Python 服务可能显示 `CANCELED`。这是 Docker BuildKit 因一个必要基础镜像下载失败而取消同一构建中的其他任务，不代表 Python 代码失败。

**原因**

本机访问 `auth.docker.io` 时，IPv4 连接被重置，IPv6 地址超时，导致无法取得镜像拉取令牌。

**解决方案**

先从当前网络可达的官方镜像同步源预拉取，再打成项目 Dockerfile 使用的标准标签。以下为本次环境验证可用的示例，镜像源可用性会随网络变化：

```text
docker pull docker.1ms.run/library/node:24-alpine
docker tag docker.1ms.run/library/node:24-alpine node:24-alpine

docker pull docker.1ms.run/library/nginx:1.27-alpine
docker tag docker.1ms.run/library/nginx:1.27-alpine nginx:1.27-alpine

docker pull docker.m.daocloud.io/library/python:3.12-slim
docker tag docker.m.daocloud.io/library/python:3.12-slim python:3.12-slim

docker pull docker.m.daocloud.io/library/mysql:8.4
docker tag docker.m.daocloud.io/library/mysql:8.4 mysql:8.4
```

然后重新启动：

```text
make start
```

也可以长期在 Docker Desktop 中配置可用的 registry mirror，但不要把某个第三方镜像地址硬编码进项目 Dockerfile。

**验证方式**

```text
docker images
```

确认存在：

```text
node:24-alpine
nginx:1.27-alpine
python:3.12-slim
mysql:8.4
```

随后 `make start` 会优先复用本地镜像。

### Docker 配置文件访问被拒绝

**现象**

```text
WARNING: Error loading config file: open C:\Users\...\ .docker\config.json: Access is denied
```

**原因**

- 当前运行用户无法读取 `.docker/config.json`。
- 终端、CI 或沙箱用户与 Docker Desktop 登录用户不一致。
- 文件 ACL 被修改。

**解决方案**

- 如果 `docker info`、`docker compose config` 后续命令成功，该警告本身不阻塞构建。
- 优先改用启动 Docker Desktop 的同一 Windows 用户运行命令。
- 检查该文件的 ACL，或者在受控环境中为当前用户指定独立且可写的 `DOCKER_CONFIG` 目录。
- 不要在排查过程中输出或提交 `config.json`，其中可能包含 registry 凭证。

### 端口被占用

**现象**

```text
Bind for 0.0.0.0:3000 failed: port is already allocated
```

可能是 `3000`、`8001`、`8002` 或 `3306`。

**解决方案**

运行图形配置器：

```text
python configure.py
```

在“Mall Service 与数据库”页修改 `deployment.host_ports` 下对应的宿主机端口。例如 Web 端口冲突时，把“Web 访问端口”从 3000 改成 3100。保存后：

```text
make restart
make check
```

自检脚本会读取 `config/config.yaml` 中的 `deployment.host_ports.web`，不需要设置 `WEB_PORT` 环境变量。

### 容器构建或健康检查失败

**现象**

`make start` 一直等待，或 `make ps` 中某服务为 `unhealthy`。

**解决方案**

```text
make ps
make logs
```

重点检查：

- `mysql`：数据目录权限、初始化 SQL 报错、数据卷状态。
- `mall-service`：数据库连接、模型导入、SQLAlchemy/MySQL 兼容问题。
- `agent-service`：OpenAI Agents SDK 依赖或 `app.main:app` 导入错误。
- `web`：npm 构建、TypeScript 类型检查或 Nginx 配置。

修复后单独重建对应服务：

```text
docker compose up -d --build --wait mall-service
```

### 容器内执行 `compileall` 出现 Permission denied

**现象**

```text
PermissionError: [Errno 13] Permission denied: 'app/__pycache__'
```

**原因**

Python 镜像按最小权限以非 root 用户 `app` 运行，源码目录属于 root，运行时不需要写 `__pycache__`。这不是服务启动失败。

**解决方案**

直接导入模块验证语法和运行时：

```text
docker compose exec mall-service python -c "import app.main; print(app.main.app.title)"
docker compose exec agent-service python -c "import app.main; print(app.main.app.title)"
```

或在内存中编译源码，不写字节码文件。

## Make 与操作系统

### Windows Make 使用错误 Shell 语法

**现象**

```text
! was unexpected at this time.
make: *** [Makefile:...: env] Error 255
```

**原因**

Windows Chocolatey 的 GNU Make 默认通过 `cmd.exe` 执行 target；把 Bash 的 `if [ ... ]` 直接写进通用 target 会失败。

**解决方案**

当前 Makefile 已按 `OS=Windows_NT` 分支：Windows 调用 PowerShell 脚本，macOS/Linux 调用 Bash 脚本。保持该结构，新增 Make target 时不要在 Windows 分支中使用 POSIX Shell 语法。

也可以显式执行：

```powershell
make check-win
```

```bash
make check-mac
```

### PowerShell 阻止 npm 脚本

**现象**

```text
npm.ps1，因为在此系统上禁止运行脚本
```

**原因**

Windows PowerShell 执行策略阻止 `npm.ps1`，但 `npm.cmd` 仍可直接执行。

**解决方案**

本地开发使用：

```powershell
npm.cmd install
npm.cmd run dev
npm.cmd run build
```

仓库中的 PowerShell 安装、测试脚本已优先选择 `npm.cmd`。Docker 构建不经过 Windows PowerShell 执行策略。

### PowerShell 5.1 把 JSON 数组计数为 1

**现象**

接口实际返回 3 个商品，但旧自检脚本报告：

```text
Expected 3 seeded products from MySQL, got 1.
```

**原因**

Windows PowerShell 5.1 对管道结果使用 `@(...)` 包裹 `ConvertFrom-Json` 时，会把整个集合当成一个对象计数。

**解决方案**

先赋值，再计数：

```powershell
$products = $response.Content | ConvertFrom-Json
$count = @($products).Count
```

当前 `scripts/check.ps1` 已修复。升级代码后重新执行 `make check-win`。

### Windows 中输入 bash 打开 WSL 并提示 ACCESS_DENIED

**现象**

```text
WSL/E_ACCESSDENIED
```

**原因**

Windows 的 `bash.exe` 指向 WSL；当前终端无权访问 WSL 发行版。项目在 Windows 上不需要 WSL 来执行自检。

**解决方案**

使用 `make check-win`，或直接用 Git Bash 执行 `bash scripts/check.sh`。macOS 使用 `make check-mac`。

### 找不到 make

**现象**

```text
'make' is not recognized
```

**解决方案**

- Windows：通过 Chocolatey 或 MSYS2 安装 GNU Make，并确保 `make --version` 可用。
- macOS：安装 Xcode Command Line Tools；若只有 `gmake`，把 README 中的 `make` 替换为 `gmake`。
- Docker 命令本身可运行但 make 不可用时，可临时执行 `docker compose up -d --build --wait`，但标准流程仍建议修复 make。

## Web 与前端

### npm 安装卡住或缓存不完整

**现象**

`npm install` 长时间无输出，或离线模式报：

```text
ENOTCACHED
cache mode is 'only-if-cached'
```

**原因**

- 当前网络不能访问配置的 npm registry。
- 本机缓存只有包元数据，没有完整 tarball。
- 缺少 `package-lock.json` 时 Docker 镜像会改用 `npm install`。

**解决方案**

- 首选 Docker 部署；镜像内 npm 使用容器网络。
- 如容器内 npm 也慢，检查 Docker Desktop 网络与 DNS。
- 本地开发时切换为可达 registry 或修复代理后重新安装。
- 不要删除完整可用的 Docker 构建缓存；仅源码变化时会复用依赖安装层。

**验证方式**

Web 镜像构建应出现：

```text
tsc --noEmit && vite build
vite ... building client environment for production...
✓ built in ...
```

### 状态页显示服务离线

**现象**

`/status` 某个通道为红色“离线”，顶部显示“2 路已通，1 路待处理”或“信号尚未接通”。

**解决方案**

1. 执行 `make check` 确认是哪一个公共端点失败。
2. 执行 `make ps` 查看容器状态。
3. 执行 `make logs` 查看对应服务。
4. 单独检查：

   ```text
   curl http://127.0.0.1:3000/healthz
   curl http://127.0.0.1:3000/api/agent/health
   curl http://127.0.0.1:3000/api/mall/health
   ```

5. 修复后点击“重新自检”，或等待 15 秒自动巡检。

如果 Mall Service 已停止，页面显示 502/504 对应的“服务连接失败，请确认服务已启动”属于预期降级，不是前端故障。

### 根路径 Demo 空白或商品图片缺失

**现象**

- 打开 `/` 后没有出现 Figma Make 导购工作台。
- 三张推荐卡片存在，但笔记本图片为空。
- `/status` 正常，只有 `/` 异常。

**原因**

- 根路径由 `index.html`、`src/main.tsx`、`App.tsx` 和 Demo 的 `index.css` 构建。
- `/status` 由独立的 `status.html`、`src/status-main.tsx` 和 `status.css` 构建，两者互不依赖。
- 商品图来自 `web/public/0.webp`、`1.webp`、`2.webp`，缺少公共资源时页面本身仍会渲染，但图片请求返回 404。

**解决方案**

1. 确认资源可访问：

   ```text
   curl -I http://127.0.0.1:3000/0.webp
   curl -I http://127.0.0.1:3000/1.webp
   curl -I http://127.0.0.1:3000/2.webp
   ```

2. 重新构建 Web：

   ```text
   docker compose up -d --build --wait web
   ```

3. 执行完整自检，确认 `demo-page` 和 `status-page` 同时通过：

   ```text
   make check
   ```

4. 本地开发时分别使用 `http://localhost:5173/` 和 `http://localhost:5173/status`，不要用 Demo 的 hash 或 `/status` 地址打开工作台。

### 页面仍显示旧错误文案或旧静态资源

**原因**

浏览器或 Nginx 缓存了旧构建产物。

**解决方案**

```text
docker compose up -d --build --wait web
```

然后强制刷新浏览器。若仍异常，检查 `docker compose logs web` 和 `/status` 返回的 HTML。

## Agent Service 与模型接口

### 未完成模型配置

**现象**

- `make check` 通过，Agent 状态为在线。
- 调用聊天接口返回：

  ```text
  HTTP 503
  模型配置不完整；服务已启动，但暂时不能调用模型。
  ```

**原因**

这是刻意设计的降级行为。基础设施启动和健康检查不依赖外部模型服务。

**解决方案**

运行根目录图形化配置程序：

```text
python configure.py
```

在“快速设置”中填写 Base URL 和“模型 API 密钥”，点击“测试连接并获取模型列表”，再从“模型名称”下拉框选择可用模型并保存。保存位置是 `config/config.yaml`。然后：

```text
make restart
make check
```

`config/config.yaml` 已加入 `.gitignore`，可以保存本机密钥；不要提交、复制或发送这个实际文件，也不要把密钥写入 README、源码、日志或导出的 Codex 对话。

### 模型调用返回 502

**现象**

Agent 健康检查为在线，但 `POST /api/agent/v1/chat` 返回 502。

**解决方案**

检查：

- `config/config.yaml` 中的 `model.api_key` 是否有效。
- 同一文件中的 `model.base_url` 与 `model.name` 是否正确。
- 容器是否能访问所填写的模型 API 地址。
- 账号额度或速率限制。

```text
make logs
```

日志中会记录 Agents SDK 调用失败；API 响应不会返回密钥。若错误提示商品或订单工具不可用，再检查 `MALL_SERVICE_URL` 和 Mall 容器健康状态。

### agent-service 启动时报 OpenAI Agents SDK 导入错误

**解决方案**

1. 查看构建日志，确认 `openai-agents` 安装成功。
2. 重建 Agent 镜像：

   ```text
   docker compose build --no-cache agent-service
   docker compose up -d --wait agent-service
   ```

3. 验证导入：

   ```text
   docker compose exec agent-service python -c "import agents, app.main; print('ok')"
   ```

## Mall Service 与 MySQL

### Mall Service 无法连接 MySQL

**现象**

```text
GET /api/mall/health -> HTTP 503
```

响应为 `status: degraded`、`database: down`。

**解决方案**

1. 检查容器：

   ```text
   make ps
   make logs
   ```

2. 确认 `mysql` 为 `healthy`。
3. 确认 `config/config.yaml` 中 `mysql.host`、`mysql.port`、`mysql.database`、`mysql.user` 和 `mysql.password` 正确。通过 `make restart` 启动时，包装脚本会自动为已有数据卷同步账号密码；如果绕过 Make 直接运行 `docker compose up`，账号不会自动同步。
4. 修改过数据库密码但继续使用旧 `mysql_data` 卷时，MySQL 不会自动更新旧用户密码。开发环境可备份后 `make reset`；非开发环境应使用 `ALTER USER` 迁移，不能删除数据卷。

**验证方式**

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/mall/health
```

应返回 `status: ok`、`database: up`。

### 数据库初始化或种子数据缺失

**现象**

```text
Expected 3 seeded products from MySQL, got 0/1/...
```

或修改 `001_schema.sql` / `002_seed.sql` 后旧库没有变化。

**原因**

MySQL 官方镜像只在空数据卷首次启动时执行 `/docker-entrypoint-initdb.d`。

**解决方案**

- 开发阶段需要彻底重建 mock 数据时：

  ```text
  make reset
  make start
  make check
  ```

  该命令会永久删除本地 MySQL 数据卷。
- 已进入共享或生产环境时，新增顺序 SQL 迁移并保持可重复执行；`make start/restart` 会通过 `scripts/mysql_migrations.py` 读取 `schema_migrations` 并应用尚未记录的文件。不要修改已应用迁移或删除数据卷。
- 若迁移失败，先检查 `schema_migrations` 和 `docker compose logs mysql`；不要手工修改版本记录掩盖失败。
- 检查初始化日志是否成功执行：

  ```text
  docker compose logs mysql
  ```

**验证方式**

```text
curl http://127.0.0.1:3000/api/mall/v1/products
```

应返回 3 个 `active` 商品。

### 创建订单成功但模拟支付失败

**现象**

`POST /api/mall/v1/orders/{id}/pay` 返回 409。

**原因**

- 订单不是 `unpaid`，例如已支付或已取消。
- 数据库约束或事务失败。

**解决方案**

先查询：

```text
curl http://127.0.0.1:3000/api/mall/v1/orders
```

确认订单状态。异常时查看：

```text
docker compose logs mall-service
```

创建订单会写入 `orders`、`order_items` 和 `order_status_history`；支付成功后的历史应为 `unpaid -> paid`。

## Codex 导出问题

### 找不到会话

**现象**

```text
ERROR: session ... not found
```

**解决方案**

列出本地会话并复制完整 ID：

```bash
node .skills/codex-export/scripts/export.mjs --list
```

当前会话导出：

```powershell
node .skills/codex-export/scripts/export.mjs $env:CODEX_THREAD_ID codex_sessions/example.md
```

```bash
node .skills/codex-export/scripts/export.mjs "$CODEX_THREAD_ID" codex_sessions/example.md
```

### 只看到用户问题，没有 Codex 回答

**原因**

不同 Codex rollout 版本把最终回答记录在 `phase: final_answer` 或旧格式 `channel: final`。只检查其中一个字段会漏掉回答。commentary 是中间进度，必须排除。

**解决方案**

当前 Node 和 Python 导出器均兼容两种格式。确保使用仓库中的 `.skills/codex-export`，不要使用会导出 commentary 的旧版本。

### 担心导出包含工具调用或中间过程

**规则**

项目内导出器固定 brief-only。文件头包含 Session ID、本地时间、Source、Workspace、Model 和分隔线，正文只允许两个二级标题：

```text
## 👤 User
## 🤖 Codex
```

不应出现工具调用、工具输出、reasoning、commentary、developer/system 或环境注入。

**验证方式**

```bash
node .skills/codex-export/scripts/export.mjs "$CODEX_THREAD_ID" codex_sessions/check.md
```

然后搜索二级标题，只应看到 `👤 User` 和 `🤖 Codex`。文件内容中出现“工具调用”等词语，可能只是用户或 Codex 在讨论规则；判断依据是标题角色和原始消息类型，不是关键词出现。

### Windows 控制台显示导出内容乱码

**原因**

文件以 UTF-8 保存，但较旧的 Windows PowerShell 控制台默认按系统代码页显示中文。

**解决方案**

使用编辑器打开，或显式指定编码：

```powershell
Get-Content -Encoding UTF8 codex_sessions/example.md
```

不要重新以 ANSI/GBK 保存导出文件。

## 提交问题前的检查清单

```text
docker info
make ps
make check-win   # Windows；macOS 使用 make check-mac
```

收集日志时：

```text
docker compose logs --tail=200
```

提交问题记录时不要包含 `config/config.yaml`、数据库生产密码、Docker `config.json` 或其他凭证。

