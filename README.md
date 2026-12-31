# my-mall · 智选 Agent 电商导购工作台

这是一个以 Figma Make「电商导购工作台」为业务原型初始化的 monorepo。当前版本已交付可部署底座，并把根路径 Demo 接入了真实的多轮导购链路：

- React + Vite 多轮导购工作台（根路径 `/`）与独立 `/status` 系统状态页
- Python + FastAPI + OpenAI Agents SDK 的通用模型导购 Agent 服务
- Redis 热缓存与 MongoDB 非关系型会话归档，分别承担低成本恢复和永久留档
- Python + FastAPI + MySQL 的 mock 商品、购物车、收藏和订单业务服务
- Docker Compose 一键部署、健康检查与跨平台 Make 命令

## 项目结构

```text
my-mall/
├─ web/                  React + Vite + Nginx
├─ agent-service/        FastAPI + OpenAI Agents SDK + Uvicorn
│  ├─ app/agent.py       Agent 本体（模型、Prompt、工具装配）
│  ├─ app/agent_loop.py  Agent Loop / ReAct 执行
│  ├─ app/api/           FastAPI 路由与 HTTP/SSE 协议边界
│  ├─ app/chat/          对话、开场白、会话编排与推荐商品用例
│  ├─ app/llm/           大模型 HTTP 客户端与模型适配
│  ├─ app/storage/       Redis 缓存、MongoDB 归档与 Agents SDK 会话适配
│  ├─ app/tools/         Mall 工具定义与内部业务客户端
│  ├─ storage/init/      MongoDB 首次初始化与索引迁移
│  └─ prompts/           Markdown Prompt 文件
├─ mall-service/         FastAPI + SQLAlchemy + Uvicorn + MySQL
│  └─ db/init/           首次启动自动执行的表结构与种子数据
├─ config/               运行时 YAML 与无密钥示例
├─ doc/                  架构与数据库设计
├─ scripts/              Windows PowerShell / macOS Bash 安装、自检、测试
├─ codex_sessions/       仅用户与 Codex 最终回答的对话导出
├─ .skills/codex-export/ 固定 brief-only 的本地导出技能
├─ docker-compose.yml
├─ Makefile
├─ configure.py          根目录图形化配置程序
├─ ERROR.md              常见问题与故障排查
└─ AGENTS.md
```

架构细节见 [doc/architecture.md](doc/architecture.md)，数据库设计见 [doc/database.md](doc/database.md)，状态归属与恢复规则见 [doc/state-model.md](doc/state-model.md)，常见问题与解决方案见 [ERROR.md](ERROR.md)。DrawDB/DBML 设计源位于 `doc/database.mysql.dbml` 和 `doc/database.agent.dbml`。

## 推荐方式：Docker 部署

### 前置条件

- Docker Desktop，已启动且 `docker info` 成功
- GNU Make
- Windows 或 macOS 终端

无需在宿主机安装 Python 也能运行 Docker 部署。

### 1. 配置

Agent 与 Mall Service 的启动配置统一放在 `config/`：

- `config/config.yaml`：实际运行文件，可以保存 API 密钥，已被 Git 忽略；
- `config/config.example.yaml`：无密钥示例模板，会进入 Git；
- `configure.py`：根目录图形化配置程序。

推荐直接打开图形界面：

```text
python configure.py
```

或：

```text
make config-ui
```

界面把字段分为“快速设置”“Agent Service 高级设置”“Mall Service 与数据库”，每个字段都提供用途、安全注意事项和取值范围说明。Redis、MongoDB 的地址、数据库名与超时，开场白缓存有效期，MySQL 用户名和密码，以及 Web、Agent API、Mall API、MySQL、Redis、MongoDB 的宿主机访问端口都可以在界面中修改。选择 Docker Compose 或本地开发预设会自动填写相关内部地址。

模型供应商、模型名、Base URL、密钥、温度、最大输出和超时位于 `config/config.yaml` 的 `model` 段。任何提供 OpenAI 兼容 Chat Completions 接口的模型服务都可以使用：

```yaml
model:
  provider: openai-compatible
  name: ""
  base_url: ""
  api_key: "在这里填写你的密钥"
```

在图形化配置器填写 API 密钥和 Base URL 后，点击“测试连接并获取模型列表”。成功后，“模型名称”会变成可选择的模型下拉列表。也可以手动输入服务商提供的模型 ID。

系统 Prompt 不写在 Python 源码中：导购 Agent 由 `agent.instructions_file` 指向 [prompts/shopping_agent.md](agent-service/prompts/shopping_agent.md)，新会话开场白 Agent 由 `agent.welcome_instructions_file` 指向 [prompts/welcome_agent.md](agent-service/prompts/welcome_agent.md)。

FastAPI 协议层位于 `agent-service/app/api/`，只处理路由、HTTP 错误和 SSE 编码；对话应用层位于 `agent-service/app/chat/`。`ChatService` 组合对话、开场白和会话存储用例：`ConversationService` 管理会话锁、通过 `CachedPersistentSession` 读写会话并调用 `AgentLoop`，`WelcomeService` 管理开场白生成与缓存，`ConversationStore` 管理会话生命周期和显式删除。存储适配集中在 `agent-service/app/storage/`：MongoDB 保存不可自动淘汰的永久会话，Redis 保存可重建的会话热缓存和带 TTL 的系统内容。

Web 源码位于 `web/src/`：`App.tsx` 只做入口分流，`api/` 封装同源请求，`features/` 按工作台、聊天、商品、购物车、订单、会话、分享和状态页组织，`shared/` 放通用展示能力。`features/workspace/WorkspacePage.tsx` 只组合布局与功能，后端请求和业务状态分别位于对应功能 hook，领域映射不再放在页面或 React 组件中。

会话列表的 `conversationId` 与页面消息快照会写入浏览器 `localStorage`；页面重新加载后先显示本地快照，再通过 Agent Service 的只读会话接口从 MongoDB 归档恢复并校准正文。仅保存了标题的旧记录会按首条用户提问匹配服务端会话。

与大模型的 HTTP 连接独立封装在 `agent-service/app/llm/`：该模块读取 YAML 模型参数，创建 `AsyncOpenAI` 客户端并包装成 Agents SDK 的 `OpenAIChatCompletionsModel`。`agent.py` 不直接创建或配置模型 HTTP 客户端。

真实密钥直接保存到本机 `config/config.yaml`，由服务启动时读取，不通过 `.env` 或启动进程环境加载。不要提交或分享这个实际配置文件。`model.api_key` 为空时，六个服务和 `/status` 仍可正常启动，但 `POST /api/agent/v1/chat` 与 `POST /api/agent/v1/chat/stream` 都会返回 503。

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
4. 等待 Web、两个应用服务、MySQL、Redis 和 MongoDB 六个容器通过 Compose healthcheck。

`make check` 会经 Web 入口验证：

- `/healthz` 的 Web 状态；
- `/api/agent/health` 的 Agent 状态；
- `/api/mall/health` 以及真实 MySQL 查询结果；
- 根路径 `/` 的 Figma Make Demo 页面 HTTP 200；
- `/status` 页面 HTTP 200；
- MySQL 种子返回 9 个商品，用于验证推荐卡片的横向滚动与多商品对比。
- `session-cache` 的 Redis `PING` 与 `session-archive` 的 MongoDB 可写主节点状态。

### 3. 访问

- 导购工作台 Demo：<http://localhost:3000/>
- 系统状态页：<http://localhost:3000/status>
- Web 健康检查：<http://localhost:3000/healthz>
- Agent 健康检查：<http://localhost:3000/api/agent/health>
- Agent Swagger：<http://localhost:8001/docs>
- Mall 健康检查：<http://localhost:3000/api/mall/health>
- Mall Swagger：<http://localhost:8002/docs>
- Mall 种子商品：<http://localhost:3000/api/mall/v1/products>

### 多轮导购 API

前端首次发送时生成 `conversation_id`，后续追问复用它：

```http
POST /api/agent/v1/chat/stream
Accept: text/event-stream
Content-Type: application/json
```

```json
{
  "message": "再推荐一台更便宜、适合写代码的",
  "conversation_id": "2f1d95bd-9f8d-4b91-b94c-2217be9db9a6",
  "turn_id": "c42f8923-77dc-4ff1-8cea-2abb528b3fa9",
  "customer_id": 1
}
```

Agent Service 通过实现 OpenAI Agents SDK `Session` 协议的 `CachedPersistentSession` 保存会话：每个批次先写 MongoDB，再更新 Redis；缓存丢失时从 MongoDB 重建。它通过函数工具查询 Mall Service 的商品和订单。聊天接口以 `text/event-stream` 返回 SSE，前端通过 `fetch` 读取事件流并立即更新当前气泡，不需要等整段回答生成完成。事件协议如下：

| SSE 事件 | 数据 | 前端行为 |
| --- | --- | --- |
| `meta` | `conversation_id`、`turn_id`、`agent`、`provider`、`model` | 绑定本轮会话与幂等轮次 |
| `delta` | `channel: analysis \| answer` 与增量 `delta` | 实时追加到对应气泡并重新渲染 Markdown |
| `step.started` | 步骤 `id` 与语义摘要 `label` | 新增一个执行中步骤 |
| `step.completed` | 步骤 `id` 与完成摘要 `label` | 将对应步骤标记为已完成 |
| `step.failed` | 步骤 `id` 与失败摘要 `label` | 将对应步骤标记为未完成 |
| `done` | 完整 `ChatResponse` | 用最终 `analysis`、`answer`、`products`、`next_questions` 校准界面；`tool_calls` 仅保留接口兼容 |
| `error` | `detail` | 保留已经收到的内容并显示错误信息 |

后端会把 Agents SDK 的模型调用、工具调用与工具输出概括成“正在理解你的需求”“正在检索商品”“已完成商品检索”等语义步骤；`step.*.data.label` 不包含内部工具名、参数或接口地址。前端以“执行过程”下拉面板展示步骤，生成中可收起或展开，生成结束后仍保留该面板与用户选择的展开状态。

带标签的模型输出会在流式解析后分别进入分析或结果通道；模型未遵守标签格式时，正文会直接作为结果流式展示。`history` 字段仅用于首次接入一个尚无服务端记录的旧会话或恢复本地历史。原 `POST /api/agent/v1/chat` 聚合 JSON 接口继续保留，供兼容调用方使用。

相同的 `turn_id` 在状态为 `completed` 时直接返回原结果，不重复调用模型。Agent 启动时会把遗留的 `pending/streaming` 轮次标记为 `failed`。会话恢复接口如下：

- `GET /api/agent/v1/conversations?customer_id=1`：会话摘要、标题、分组、置顶与归档状态。
- `GET /api/agent/v1/conversations/{conversation_id}`：公开对话正文、商品与轮次状态。
- `PUT /api/agent/v1/conversations/{conversation_id}`：在首条消息前创建空会话元数据。
- `PATCH /api/agent/v1/conversations/{conversation_id}`：保存标题、分组、置顶和归档状态。
- `GET|POST|DELETE /api/agent/v1/conversation-folders`：保存空分组定义。

### 购物车 API

- `GET /api/mall/v1/cart?customer_id=1`
- `PUT /api/mall/v1/cart/items/{product_id}?customer_id=1`
- `DELETE /api/mall/v1/cart/items/{product_id}?customer_id=1`
- `DELETE /api/mall/v1/cart?customer_id=1`
- `POST /api/mall/v1/cart/checkout?customer_id=1`

购物车保存在 MySQL，每个用户一条当前购物车；数量修改使用绝对值 `PUT`，网络重试不会重复累加。结算创建一个多商品订单，并通过 `idempotency_key` 保证响应丢失后的重试不会重复下单。

用户会话在 `agent_data` 命名卷中的 Redis 里保持热缓存且不设置 TTL，Redis 固定使用 `noeviction`，同时开启 AOF 与 RDB；完整会话永久保存在 `agent_sessions` 命名卷中的 MongoDB。Redis 丢失或过期缓存可由 MongoDB 重建，不消耗模型 Token。模型生成的六类开场白与 2 条冷启动问题一起按模型、Prompt 和切入角度缓存，默认 24 小时后过期并按需重算；系统内容的通用缓存也提供同样的 TTL 能力。开场白使用独立 Token 预算，模型偶发返回空正文时重试一次，仍失败则使用本地正向开场白。冷启动问题直接显示在开场白之后，底部栏只保留固定引导按钮“对比下”。

用户永久删除会话时，前端调用 `DELETE /api/agent/v1/conversations/{conversation_id}`，服务在同一事务删除 MongoDB 元数据、原始条目和公开轮次，再清理 Redis 缓存。除该显式删除外，用户会话不设置自动过期。`make reset` 会删除本地 MySQL、Redis 和 MongoDB 三个数据卷，是破坏性操作。

## Make 命令

| 命令 | 说明 |
| --- | --- |
| `make help` | 显示命令 |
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
- MySQL 8.4、Redis 7.4、MongoDB 8.0（或通过 `python scripts/compose.py up -d mysql session-cache session-archive` 启动依赖）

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

## 配置与运行期覆盖

[config/config.yaml](config/config.yaml) 是 Agent Service 与 Mall Service 的统一启动配置，包含：

- `service` / `agent` / `model` / `runtime`：Agent Service；
- `session_cache`：Redis 地址、键前缀、连接超时和开场白 TTL；
- `session_archive`：MongoDB 地址、数据库名、连接超时、副本集名称和旧 SQLite 迁移路径；
- `mysql`：MySQL 主机、内部端口、数据库名、应用用户、用户密码、root 密码；
- `deployment.host_ports`：Web、Agent API、Mall API、MySQL、Redis、MongoDB 的宿主机访问端口；
- `mall`：Mall Service、CORS 与日志环境；
- Prompt 路径、模型参数、会话上限和工具超时。

Compose 会把 `config/config.yaml` 只读挂载到容器 `/config/config.yaml`。Agent 与 Mall Service 的模型密钥、数据库连接、接口地址、缓存和归档位置全部直接从该 YAML 读取。

由于 Docker Compose 本身不能解析任意 YAML 结构，`scripts/compose.py` 会在启动 Docker 前读取同一份配置，把 MySQL 初始化密码和宿主机端口交给 Compose。它不会创建 `.env`，也不会让应用服务从进程环境读取模型密钥或业务配置。`make start` 会在 `config/config.yaml` 不存在时自动从示例复制。

如果 `my-mall_mysql_data` 数据卷已经初始化，包装脚本会在启动时生成 `config/.runtime/mysql-accounts.sql`（已被 Git 忽略且只供本机使用），通过 MySQL 的 `--init-file` 在开放连接前幂等同步应用用户、数据库权限和 root 密码。因此修改数据库密码后运行 `make restart` 即可，不需要删除数据卷。该同步由 Make/包装脚本执行；直接运行原始 `docker compose up` 不会触发。

`Makefile` 显式设置 `COMPOSE_DISABLE_ENV_FILE=1`，因此即使目录中误创建了 `.env`，`make start`/`make stop` 等命令也不会读取它。

## 自检失败排查

```text
make ps
make logs
make check
```

- `web` 离线：检查 `WEB_PORT`、Nginx 日志和容器状态。
- `agent-service` 离线：检查 Python 依赖、YAML 路径和 `app.main:app` 导入日志；模型配置为空不会导致启动失败。
- `mall-service` 离线或 503：优先检查 MySQL 健康、数据库密码与初始化日志。
- 修改了初始化 SQL 但旧卷没有重建：`scripts/compose.py` 会在 `make start/restart` 后按 `schema_migrations` 顺序执行尚未应用的新迁移；不要改写已经记录的迁移文件，排查时先查看 `schema_migrations`。

完整的故障现象、原因、解决方案和验证命令见 [ERROR.md](ERROR.md)，包括 Docker Hub 拉取超时、Docker 引擎权限、Windows Make/PowerShell、npm、MySQL 初始化、模型配置和 Codex 导出问题。

## 当前边界

当前仍是产品原型而非生产商城：

- 根路径工作台已经调用 Agent Service 进行多轮导购；商品推荐卡、商品详情、购物车、收藏和订单来自 Mall Service mock 接口。
- Agent 工具当前只读查询商品和订单。下单、收藏和模拟付款由前端直接调用 Mall Service，不授予模型写操作能力。
- `agent_loop.py` 的流式路径通过 Agents SDK 的 `Runner.run_streamed` 执行 Reason → Act → Observe 循环，并逐块转发文本与工具事件；兼容聚合接口仍使用 `Runner.run`。每轮工具结果会回到模型，直到生成最终回答或达到 `runtime.max_turns`。
- 通用模型兼容性基于 OpenAI Agents SDK 的 `OpenAIChatCompletionsModel`；实际回答质量仍取决于所选模型、接口兼容性与网络。
- Mall Service 仍是 mock，不含真实登录、库存并发、支付安全与物流履约；登录体系将在 Agent 主要能力稳定后接入。
- 会话永久留档与热缓存已分离，并支持用户显式删除；后台查看仍通过 MongoDB 查询，尚未提供带管理员鉴权的查看界面。多实例部署还需要分布式会话锁、存储账号鉴权、TLS 与备份策略。
- 旧版 `conversations.sqlite3` 会按会话幂等迁移到 MongoDB，原文件保持不变。旧库没有用户身份字段，因此迁移记录的 `customer_id` 固定为 `0`，后台可据此识别为历史未归属会话。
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

