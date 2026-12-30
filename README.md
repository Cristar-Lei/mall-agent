# my-mall · 智选 Agent 电商导购工作台

这是一个以 Figma Make「电商导购工作台」为业务原型初始化的 monorepo。当前版本已交付可部署基础底座，并从 `code.zip` 复原完整 Demo：

- React + Vite 导购工作台 Demo（根路径 `/`）与独立 `/status` 系统状态页
- Python + FastAPI + OpenAI Agents SDK 导购 Agent 服务
- Python + FastAPI + MySQL 的 mock 业务服务
- Docker Compose 一键部署、健康检查与跨平台 Make 命令

## 项目结构

```text
my-mall/
├─ web/                  React + Vite + Nginx
├─ agent-service/        FastAPI + OpenAI Agents SDK + Uvicorn
├─ mall-service/         FastAPI + SQLAlchemy + Uvicorn + MySQL
│  └─ db/init/           首次启动自动执行的表结构与种子数据
├─ doc/                  架构与数据库设计
├─ scripts/              Windows PowerShell / macOS Bash 安装、自检、测试
├─ codex_sessions/       仅用户与 Codex 最终回答的对话导出
├─ .skills/codex-export/ 固定 brief-only 的本地导出技能
├─ docker-compose.yml
├─ Makefile
├─ ERROR.md              常见问题与故障排查
├─ AGENTS.md
└─ .env.example
```

架构细节见 [doc/architecture.md](doc/architecture.md)，数据库设计见 [doc/database.md](doc/database.md)，常见问题与解决方案见 [ERROR.md](ERROR.md)。

## 推荐方式：Docker 部署

### 前置条件

- Docker Desktop，已启动且 `docker info` 成功
- GNU Make
- Windows 或 macOS 终端

无需在宿主机安装 Python 也能运行 Docker 部署。

### 1. 配置

首次执行 `make start` 会从 `.env.example` 自动创建 `.env`。也可以手动创建：

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

macOS：

```bash
cp .env.example .env
```

如需真实 Agent 对话，在 `.env` 中设置：

```dotenv
OPENAI_API_KEY=你的密钥
OPENAI_MODEL=gpt-4.1-mini
```

不设置 `OPENAI_API_KEY` 时，三个服务和 `/status` 仍可正常启动；`POST /api/agent/v1/chat` 会返回 503。

### 2. 启动、自检、停止

Windows PowerShell：

```powershell
make start
make check-win
make stop
```

macOS：

```bash
make start
make check-mac
make stop
```

也可以使用自动识别平台的统一命令：

```text
make start
make check
make stop
```

`make start` 会：

1. 构建 `web`、`agent-service`、`mall-service` 镜像；
2. 启动 MySQL 并等待健康；
3. 按依赖顺序启动三个应用服务；
4. 等待四个容器通过 Compose healthcheck。

`make check` 会经 Web 入口验证：

- `/healthz` 的 Web 状态；
- `/api/agent/health` 的 Agent 状态；
- `/api/mall/health` 以及真实 MySQL 查询结果；
- 根路径 `/` 的 Figma Make Demo 页面 HTTP 200；
- `/status` 页面 HTTP 200；
- MySQL 种子返回 3 个商品。

### 3. 访问

- 导购工作台 Demo：<http://localhost:3000/>
- 系统状态页：<http://localhost:3000/status>
- Web 健康检查：<http://localhost:3000/healthz>
- Agent 健康检查：<http://localhost:3000/api/agent/health>
- Agent Swagger：<http://localhost:8001/docs>
- Mall 健康检查：<http://localhost:3000/api/mall/health>
- Mall Swagger：<http://localhost:8002/docs>
- Mall 种子商品：<http://localhost:3000/api/mall/v1/products>

## Make 命令

| 命令 | 说明 |
| --- | --- |
| `make help` | 显示命令 |
| `make env` | 仅在 `.env` 不存在时从样例复制 |
| `make install` | 自动识别平台并安装本地开发依赖 |
| `make start` | 构建并后台启动 Docker 部署，等待 healthy |
| `make stop` | 停止并移除容器，保留 MySQL 数据卷 |
| `make restart` | `stop` 后重新 `start` |
| `make check` | 自动识别 Windows/macOS 并执行完整自检 |
| `make check-win` | PowerShell 自检 |
| `make check-mac` | Bash 自检 |
| `make ps` | 查看容器状态 |
| `make logs` | 跟踪日志 |
| `make test` | 本地构建 Web 并执行 Python 测试 |
| `make docker-build` | 只构建镜像 |
| `make reset` | **删除容器和 MySQL 数据卷**，仅用于重置本地环境 |

## Windows 说明

1. 启动 Docker Desktop，等待右下角 Docker 引擎就绪。`docker info` 应成功。
2. 确认 `make --version` 可用。可使用 Chocolatey 安装 Make，或使用带 GNU Make 的终端环境。
3. 在 PowerShell 中进入项目根目录执行 `make start`、`make check-win`、`make stop`。
4. PowerShell 脚本由 Makefile 使用 `-ExecutionPolicy Bypass -File` 调用，不修改系统执行策略。

`make install` 在 Windows 调用 `scripts/install.ps1`，会创建：

- `web/node_modules`
- `agent-service/.venv/Scripts/python.exe`
- `mall-service/.venv/Scripts/python.exe`

## macOS 说明

1. 启动 Docker Desktop，确认 `docker info` 成功。
2. 确认 `make --version`、`bash --version` 可用。若安装的是 GNU Make 且命令名为 `gmake`，将本文 `make` 替换为 `gmake`。
3. 执行 `make start`、`make check-mac`、`make stop`。

`make install` 在 macOS 调用 `scripts/install.sh`，会创建：

- `web/node_modules`
- `agent-service/.venv/bin/python`
- `mall-service/.venv/bin/python`

## 本地开发安装

Docker 部署是最推荐方式。只有需要直接调试 Python 或前端热更新时才执行本地安装：

```text
make install
```

本地前置版本：

- Node.js 22+
- Python 3.11+
- MySQL 8.4（或 `docker compose up -d mysql`）

本地安装后，三个服务分别在独立终端启动。

后端服务（Windows）：

```powershell
cd mall-service
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8002
```

```powershell
cd agent-service
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8001
```

后端服务（macOS）：

```bash
cd mall-service && .venv/bin/python -m uvicorn app.main:app --reload --port 8002
```

```bash
cd agent-service && .venv/bin/python -m uvicorn app.main:app --reload --port 8001
```

Web（macOS）：

```bash
cd web
npm run dev
```

Web（Windows PowerShell）：

```powershell
cd web
npm.cmd run dev
```

Demo 开发地址为 <http://localhost:5173/>，状态页为 <http://localhost:5173/status>。Vite 将 `/api/agent` 代理到 `8001`，将 `/api/mall` 代理到 `8002`。

本地测试：

```text
make test
```

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `WEB_PORT` | `3000` | 宿主机 Web 端口 |
| `AGENT_SERVICE_PORT` | `8001` | 宿主机 Agent 端口 |
| `MALL_SERVICE_PORT` | `8002` | 宿主机 Mall 端口 |
| `MYSQL_PORT` | `3306` | 宿主机 MySQL 端口 |
| `MYSQL_DATABASE` | `my_mall` | 数据库名 |
| `MYSQL_USER` | `mall` | 应用数据库用户 |
| `MYSQL_PASSWORD` | `mall_dev_password` | 开发密码，部署时必须替换 |
| `MYSQL_ROOT_PASSWORD` | `root_dev_password` | 开发 root 密码，部署时必须替换 |
| `OPENAI_API_KEY` | 空 | 未配置时 Agent 启动正常，对话接口 503 |
| `OPENAI_MODEL` | `gpt-4.1-mini` | OpenAI Agents SDK 使用的模型 |
| `APP_ENV` | `development` | 环境标识 |
| `LOG_LEVEL` | `INFO` | 日志级别 |

## 自检失败排查

```text
make ps
make logs
make check
```

- `web` 离线：检查 `WEB_PORT`、Nginx 日志和容器状态。
- `agent-service` 离线：检查 Python 依赖和 `app.main:app` 导入日志；无 OpenAI 密钥不会导致启动失败。
- `mall-service` 离线或 503：优先检查 MySQL 健康、数据库密码与初始化日志。
- 修改了初始化 SQL 但旧卷没有重建：MySQL 不会自动重跑已执行脚本。备份数据后使用 `make reset`，或显式编写并执行迁移。

完整的故障现象、原因、解决方案和验证命令见 [ERROR.md](ERROR.md)，包括 Docker Hub 拉取超时、Docker 引擎权限、Windows Make/PowerShell、npm、MySQL 初始化、OpenAI 密钥和 Codex 导出问题。

## 当前边界

当前已复原完整前台 Demo，但仍是产品原型而非生产商城：

- OpenAI 对话已留出 API 与 Agents SDK 运行时，但尚未为 Agent 接入商品/订单工具。
- Mall Service 目前是 mock，不含真实登录、库存、支付与并发控制。
- 根路径 Demo 目前使用 Figma Make 自带的浏览器端 mock 数据，尚未切换到 Agent Service 和 Mall Service API。
- `/status` 是独立的系统状态入口，与 Demo 使用不同 HTML 入口和样式，避免 Tailwind/全局样式互相污染。
- 生产前必须替换默认密码、限制 MySQL 外网暴露、增加 TLS、鉴权、备份和可观测性。

## Codex 对话导出

`.skills/codex-export` 已定制为固定 brief-only，只保留用户消息和 Codex 最终回答：

```bash
node .skills/codex-export/scripts/export.mjs --list
node .skills/codex-export/scripts/export.mjs "$CODEX_THREAD_ID" codex_sessions/example.md
```

Windows PowerShell 使用 `$env:CODEX_THREAD_ID`。导出内容不包含 reasoning、commentary、工具调用/输出、system/developer 或环境注入。

导出文件头包含 Session ID、本地时间、来源、工作区和模型；正文角色标题为 `## 👤 User` 与 `## 🤖 Codex`。

