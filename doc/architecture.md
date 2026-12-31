# 架构说明

## 1. 初始化目标

本仓库已完成可部署、可自检的 Web、Agent、Mall 与 Redis、MongoDB、MySQL 六服务底座，并把 Figma Make「电商导购工作台」Demo 接入了多轮 Agent 与 mock 业务接口。当前验收面包括根路径工作台和 `/status`：

- 浏览器通过同源路径访问 Web。
- `/` 提供多轮导购工作台；`/status` 提供独立系统状态页。
- Web 通过反向代理访问 Agent Service 和 Mall Service。
- Mall Service 对 MySQL 执行真实查询后再返回健康状态。
- Web、两个应用服务和 MySQL、Redis、MongoDB 全部就绪时，`make check` 返回成功。

## 2. 服务拓扑

```mermaid
flowchart LR
    B[Browser<br/>/ Demo · /status] -->|HTTP :3000| W[web<br/>React + Vite + Nginx]
    W -->|/api/agent/*| A[agent-service<br/>FastAPI + OpenAI Agents SDK]
    W -->|/api/mall/*| M[mall-service<br/>FastAPI + SQLAlchemy]
    A -.->|MALL_SERVICE_URL| M
    A -->|会话热缓存 / 带 TTL 系统内容| C[(Redis 7.4<br/>agent_data)]
    A -->|永久会话 JSON 归档| S[(MongoDB 8.0<br/>agent_sessions)]
    M -->|PyMySQL| D[(MySQL 8.4<br/>my_mall)]
    A -.->|OpenAI-compatible Chat Completions<br/>配置模型接口后| O[任意兼容模型服务]
```

### web

- Vite 使用多 HTML 入口：`index.html` 构建根路径 Figma Make Demo，`status.html` 构建独立状态页，两者互不引入对方的全局 CSS。
- 开发态：Vite 提供 `/`、`/status`、`/healthz` 和代理；预览态包含相同路由改写。
- 容器态：多阶段镜像将两个入口和公共图片资源放入 Nginx，Nginx 将 `/status` 映射到 `status.html`。
- 根路径工作台保留 Figma Make 的会话、商品、购物车、收藏、订单、分享与响应式交互，并通过服务层调用 Agent Service 和 Mall Service。
- 聊天请求携带 `conversation_id`；回答中的 `products` 映射为可点击商品卡，执行过程由语义化的 `step.started`、`step.completed`、`step.failed` 事件驱动，不直接向用户展示内部工具名或接口。
- 商品、购物车、收藏、订单和模拟付款调用 Mall Service；商品图片随 Web 静态资源提供。
- `/api/agent/` 代理到 `agent-service:8001`，并去掉 `/api/agent` 前缀；Nginx 对该路径关闭响应缓冲、请求缓冲和 gzip，确保 SSE 事件到达后立即转发。Vite 开发与预览代理保持同一路径规则。
- `/api/mall/` 代理到 `mall-service:8002`，并去掉 `/api/mall` 前缀。
- 浏览器只访问 Web 同源地址，不保存后端主机名，也不需要后端 CORS。

### agent-service

- Uvicorn 监听 `8001`。
- `config/config.yaml` 提供 Agent 与 Mall Service 的统一启动配置；`config/config.example.yaml` 是无密钥模板。`app/agent.py` 只负责装配 `agents.Agent`，不创建模型 HTTP 客户端，也不内嵌 Prompt 或工具实现。不强制要求模型密钥，因此基础设施可以先独立启动和自检。
- `app/api/` 只承担 FastAPI 协议边界：`router.py` 汇总路由，`system_routes.py` 提供健康接口，`chat_routes.py` 接收 `/v1/chat`、SSE 接口 `/v1/chat/stream`、开场白接口和显式删除会话接口，并负责 HTTP/SSE 编码与服务错误转换。对话流程不再写在路由或控制器中，`main.py` 也不定义业务路由。
- `app/chat/` 是对话应用层。`ChatService` 作为路由调用的用例门面，组合 `ConversationService`（同步与流式对话、轮次幂等）、`ConversationHistoryService`（会话摘要、正文、组织和分组恢复）、`WelcomeService`（开场白生成与缓存）、`ConversationStore`（会话锁、热会话和删除顺序）及 `products.py`（推荐商品整理）。依赖方向固定为 `api → chat → agent_loop / tools / llm / storage`；应用层不导入 FastAPI 协议类型，存储、模型和工具仍作为外围适配。
- `app/storage/session.py` 实现 Agents SDK 的 `Session` 协议。`app/storage/archive.py` 以 MongoDB 为永久源数据，并通过单节点副本集事务原子提交会话元数据和 JSON 条目；`app/storage/cache.py` 以 Redis 为可重建热缓存。`app/storage/legacy_migration.py` 从只读 `/legacy-data/conversations.sqlite3` 幂等导入旧会话。写入顺序固定为 MongoDB 成功后更新 Redis；缓存缺失或 Redis 故障时从 MongoDB 恢复，不能以缓存替代永久记录。
- `app/response_parser.py` 解析模型按要求输出的分析、最终结果与下一步问题三段内容；兼容模型未遵守标签格式时，根据工具结果提供安全降级。`ChatResponse` 分别返回 `analysis`、`answer`、`next_questions` 与候选商品。
- `app/stream_parser.py` 增量识别 `<analysis>`、`<result>` 与 `<next_questions>`，在标签和文本跨流式分块时保持配对，只把可公开的分析和结果增量交给 SSE 层。
- `app/step_summary.py` 把内部模型调用与工具调用映射为面向用户的中文语义标签；未知能力使用通用文案，避免泄露工具名、参数、接口地址或内部错误。
- `app/llm/` 是通用模型 HTTP 边界：`chat_model.py` 根据 YAML 的 Base URL、密钥和模型名创建 `AsyncOpenAI` 客户端，并返回 Agents SDK 的 `OpenAIChatCompletionsModel`。任何提供兼容 Chat Completions 接口的模型服务都可以接入；`agent.py` 不直接引用具体供应商客户端。
- YAML 提供 provider、模型名、Base URL、密钥、温度、输出上限与超时；密钥直接从本机 `config/config.yaml` 读取。实际文件已被 Git 忽略，模板不包含真实密钥；服务不读取 `.env` 或启动进程环境中的密钥。
- `/health` 返回 API、Agents SDK 运行时、供应商、模型名和密钥配置状态。
- `/v1/chat` 与 `/v1/chat/stream` 在 `config/config.yaml` 的 `model.api_key` 为空时返回 503；配置后每次运行都携带 `ShoppingContext` 与 `CachedPersistentSession`。`/v1/chat` 使用 `Runner.run` 返回聚合 JSON，`/v1/chat/stream` 使用 `Runner.run_streamed` 返回 `text/event-stream`。
- `GET /v1/conversations?customer_id=1` 从 MongoDB 读取会话摘要，返回标题、首条用户提问、轮数、分组、置顶和归档状态；`GET /v1/conversations/{conversation_id}` 返回经过权限校验的公开轮次，只包含用户问题、分析/结果、推荐商品、下一步问题和状态，不暴露 reasoning、工具参数或工具原始输出。`PATCH` 保存标题、分组、置顶和归档；`conversation-folders` 接口保存空分组。
- 每次聊天携带 `turn_id`。服务端在 `conversation_turns` 中记录 `pending → streaming → completed/failed/cancelled`；已完成轮次重试直接返回原结果，不重复调用模型。Agent 启动时把上次进程遗留的处理中轮次标记为失败，页面刷新后不会永久显示生成中。
- Agent Loop 使用 OpenAI Agents SDK 流式结果消费模型增量，并把底层 `response.created/completed`、`tool_called` 与 `tool_output` 等事件转换为步骤生命周期：开始时发送 `step.started`，成功时发送 `step.completed`，模型或工具失败时发送 `step.failed`；文本 delta 经分段解析后作为 `delta` 事件发送，结束后发送包含完整 `ChatResponse` 的 `done` 事件。若流已开始后发生模型错误，则发送 `error` 事件。模型推理、工具执行、观察结果写回会话和继续推理仍构成完整 ReAct 循环，直到最终回答或 `runtime.max_turns`。
- SSE 路由设置 `Cache-Control: no-cache`、`X-Accel-Buffering: no`，Nginx 同时关闭该代理路径的缓冲；`/v1/chat/stream` 的初始模型配置校验在建立流前完成，因此未配置模型仍返回 HTTP 503，而不是伪装成 200 流。
- ReAct 中模型调用最终经由 `app/llm/chat_model.py` 构造的模型对象发起 HTTPS 请求；真实网络传输由 OpenAI SDK 的 `AsyncOpenAI` 客户端承担，业务层不直接拼接模型请求 URL 或请求体。
- `app/tools/` 是工具边界：`shopping.py` 定义 `search_products`、`get_product_details`、`list_orders`，`mall_client.py` 封装对 Mall Service 的 HTTP 调用。工具只读，不直接访问 MySQL，也不提供下单或支付写权限。
- 导购 Prompt 位于 `prompts/shopping_agent.md`，开场白 Prompt 位于 `prompts/welcome_agent.md`；YAML 的 `agent.instructions_file` 与 `agent.welcome_instructions_file` 分别指向它们。`agent.py` 启动时读取并构造两个无状态入口，Prompt 修改不需要改 Python 代码。
- 新建会话时前端调用 `POST /v1/welcome`。`WelcomeService` 根据变化编号选择一个切入角度，以模型、Prompt、Agent 和角度计算缓存键；命中时直接复用 Redis 中缓存的“开场白 + 2 条冷启动问题”，不再调用模型。未命中时才通过独立的 `welcome_agent` 生成，并把开场白与冷启动问题一起写入由 `session_cache.welcome_ttl_seconds` 控制 TTL 的 Redis 键。开场白使用 512–1024 的独立 Token 预算；模型若返回空正文等 `ModelBehaviorError`，会以较低温度重试一次。仍失败时返回按角度准备的本地正向开场白与固定冷启动问题，不把失败文案暴露给用户，也不把兜底内容写入生成缓存。该 Agent 不注册业务工具、不写入会话历史。
- Redis 中的用户会话键只作为热缓存，不设置 TTL；Compose 固定 `maxmemory-policy noeviction` 并开启 AOF 与 RDB，禁止以内存淘汰自动删除用户会话。所有 Agent 会话条目以 JSON 形式逐条写入 MongoDB；`conversations` 保存归属、模型、标题、分组、置顶/归档时间、计数和修订号，`conversation_items` 保存有序 SDK 上下文，`conversation_turns` 保存可公开恢复的轮次，`conversation_folders` 保存空分组。
- `DELETE /v1/conversations/{conversation_id}` 对应用户显式永久删除，同一事务删除会话元数据、原始条目和公开轮次，再清理 Redis 热缓存。除此之外没有用户会话 TTL、定时清理或自动淘汰；开场白与后续系统内容的缓存可以独立过期。

### mall-service

- Uvicorn 监听 `8002`。
- 使用 SQLAlchemy 与 PyMySQL 连接 MySQL 8.4。
- `/health` 每次都执行 `SELECT VERSION()` 与 `SELECT DATABASE()`，不是静态存活响应。
- 已提供商品关键词/预算/内存筛选与排序、持久化购物车、收藏增删查、多商品订单创建/查询/模拟付款/删除等 mock 接口。购物车结算使用幂等键，成功后原子创建 `unpaid` 订单并移除已结算项。
- 商品与订单表继续使用 MySQL 8.4、SQLAlchemy 和 `DECIMAL` 金额；Agent Service 的 Redis 热缓存和 MongoDB 会话归档与该业务库完全分离。
- 该服务是 mock 业务服务，不承担真实鉴权、库存并发和支付安全。

### MySQL

- 数据库名默认 `my_mall`，字符集 `utf8mb4`，排序规则 `utf8mb4_0900_ai_ci`。
- 容器时区固定为 UTC，时间字段使用 `TIMESTAMP(6)`。
- 首次创建数据卷时依次执行 `mall-service/db/init/001_schema.sql` 和 `002_seed.sql`。
- 数据库结构详见 [database.md](./database.md)。

## 3. 健康检查契约

### Web

```http
GET /healthz
```

```json
{
  "status": "ok",
  "service": "web",
  "runtime": "nginx"
}
```

### Agent Service

```http
GET /api/agent/health
```

```json
{
  "status": "ok",
  "service": "agent-service",
  "version": "0.2.0",
  "environment": "development",
  "checks": {
    "api": "ok",
    "agents_sdk": "ok",
    "mall_service_configured": "ok"
  },
  "agent_runtime": "ready",
  "provider": "openai-compatible",
  "model": "",
  "model_configured": false,
  "openai_configured": false
}
```

`openai_configured` 暂时保留为 `model_configured` 的兼容别名，供旧版状态页消费；新调用方应读取 `model_configured` 和 `provider`。

### Mall Service

```http
GET /api/mall/health
```

```json
{
  "status": "ok",
  "service": "mall-service",
  "version": "0.1.0",
  "environment": "development",
  "database": "up",
  "database_version": "8.4.x",
  "latency_ms": 1.42,
  "checks": {
    "api": "ok",
    "database": "ok"
  },
  "detail": "MySQL database: my_mall"
}
```

Mall Service 无法查询 MySQL 时返回 HTTP 503 和 `status: degraded`，`/status` 会将其显示为离线。

## 4. Figma Make Demo

页面入口为 `http://localhost:3000/`，源码位于 `web/src/`。顶层按“入口组合、API 协议、业务功能、共享 UI”划分：`App.tsx` 只负责分享路径与工作台入口分流；`api/` 只封装同源 Agent、Mall 和状态接口；`features/` 按业务功能组织；`shared/` 只放与具体业务无关的渲染能力。

- `features/workspace/WorkspacePage.tsx` 是工作台组合层，只连接工作台状态、布局和各功能组件，不直接请求后端，也不承担聊天流解析或商品/订单映射。工作台专属类型与弹窗位于同一功能的 `types.ts` 和 `WorkspaceDialogs.tsx`。
- `features/chat/`：`ChatPanel.tsx` 展示聊天、行为步骤、推荐轨道和输入区；`useWorkspaceChat.ts` 持有会话列表、欢迎语、SSE 消费和前端消息状态；`StepTracker.tsx` 与 `types.ts` 负责执行过程 UI 与模型。每个聊天在 `localStorage` 中保存 `conversationId`，消息快照按 `conversationId` 单独缓存；页面启动时先用本地快照立即恢复，再读取 Agent Service 会话摘要和正文与 MongoDB 对齐。旧版只保存标题的记录会用首条提问匹配服务端摘要，恢复后写回对应会话 ID。
- `features/catalog/`、`features/cart/`、`features/orders/`、`features/storefront/`：商品模型与映射、购物车模型、订单模型与状态文案、购物车/收藏/订单数据操作各自归位。Mall 请求只在 `features/storefront/useStorefront.ts` 中编排，`StorefrontSidePanel.tsx` 只负责商品、购物车、订单和收银台展示，组件不直接调用 API。
- `features/conversations/`：`useConversations.tsx` 负责会话置顶、分组、归档、批量操作、重命名和删除；聊天类型放在独立的 `types.ts`，`model/` 负责空白会话、ID 与浏览器持久化，不再由 UI 组件充当类型所有者。
- `features/sharing/`：会话选择、链接、二维码和微信分享卡片。
- `features/status/`：独立的 `/status` 页面、状态类型和样式，复用 `api/status.ts`，不被工作台功能反向引用。
- `shared/ui/AnswerRenderer.tsx`：独立的 Markdown 渲染层，将模型返回的标题、列表、粗体、表格、代码块、链接和换行安全渲染为 React 元素，不执行原始 HTML。
- 会话列表会写入浏览器 `localStorage`。永久删除会从 `Chat[]` 中真正移除条目，并同步重映射消息、会话 ID 和当前索引；刷新页面后已删除会话不会重新出现。
- `api/agent.ts`、`api/mall.ts` 与 `api/status.ts`：同源 API 客户端与传输类型；业务状态和 UI 映射不放回 API 目录。
- `features/workspace/workspace.css`：从 Figma Make 包恢复的 Tailwind/工作台设计样式，与 `features/status/status.css` 保持入口级隔离。
- `public/0.webp`、`1.webp`、`2.webp` 与 `public/assets/products/*`：三款笔记本图片；后者与 MySQL 种子中的图片 URL 对齐。

页面首次加载时请求 `/api/mall/v1/products`、购物车、收藏和订单；发送或追问时请求 `/api/agent/v1/chat/stream`，通过 `fetch` 的流式响应读取 SSE 的 `meta`、`delta`、`step.started`、`step.completed`、`step.failed`、`done` 与 `error` 事件，并逐块追加到当前消息。Mall Service 不可用时，商品区保留内置演示数据并明确显示降级提示。

AI 回复按“执行过程 → 分析气泡 → 结果气泡”顺序展示。执行过程面板实时显示运行中、已完成和未完成步骤，右上角按钮在生成中与生成后都可收起或展开，并在同一轮会话内保留用户选择；面板只展示 `label` 语义文案。流式生成时，分析或结果气泡收到首个 `delta` 后立即出现并持续增长，`done` 到达后再校准最终内容与商品卡。桌面端启动时右侧栏默认关闭，不提前展示商品详情；只有用户主动点击商品或显式打开推荐功能时才展开。推荐商品使用横向卡片轨道，超出内容宽度时显示与卡片同蓝色系的原生横向滚动条。鼠标只要位于卡片轨道内，普通纵向滚轮或触摸板滑动都会转换为横向滚动，并阻止事件继续滚动页面；轨道外不拦截滚轮。商品卡下方会显示模型生成的下一步问题气泡，点击后直接继续对话。冷启动会话的 2 条引导问题直接放在开场白消息之后；底部推荐栏只保留固定引导按钮“对比下”（候选数大于等于 2 时显示），不再列出冷启动问题或模型生成的下一步问题。各深色、浅色服务区的纵向滚动条也分别沿用所在区域的配色。对比弹窗隐藏滚动条但保留滚动能力，每个商品的图片、名称、价格、规格和推荐理由统一放在一张圆角卡片中；点击商品后弹窗保持打开，并在右侧显示商品详情。

## 5. `/status` 页面

页面入口为 `http://localhost:3000/status`。

页面首次打开时并行请求：

| 页面通道 | 请求 | 成功条件 |
| --- | --- | --- |
| Web | `/healthz` | HTTP 200 且 `status=ok` |
| Agent Service | `/api/agent/health` | HTTP 200、`status=ok`、服务名匹配 |
| Mall Service | `/api/mall/health` | HTTP 200、`status=ok`、服务名匹配 |

- 每个请求超时 5 秒。
- 每 15 秒自动巡检一次，也可点击「重新自检」。
- 页面对每个通道展示角色、技术栈、探测地址、往返耗时和运行信息。
- 若 Agent Service 在线但模型配置不完整，启动状态仍为在线，页面会提示模型对话不可用。

## 6. Docker 部署

`docker-compose.yml` 定义六个服务：

| 服务 | 内部端口 | 主机端口（默认） | 依赖 |
| --- | --- | --- | --- |
| session-cache | 6379 | 127.0.0.1:6379 | 无 |
| session-archive | 27017 | 127.0.0.1:27017 | 无 |
| mysql | 3306 | 3306 | 无 |
| mall-service | 8002 | 8002 | mysql healthy |
| agent-service | 8001 | 8001 | mall-service、session-cache、session-archive healthy |
| web | 80 | 3000 | agent、mall healthy |

容器位于同一个 bridge 网络 `my-mall`。MySQL 数据保存在 `mysql_data`，Redis 热缓存、TTL 内容与旧 SQLite 源文件保存在 `agent_data`，MongoDB 永久会话保存在 `agent_sessions`。Compose 以 `rs0` 单节点副本集运行 MongoDB；Agent 首次连接时完成副本集引导并在事务中读写。三个卷职责分离，Web 与 Agent 均不直接连接 MySQL；Redis 和 MongoDB 只映射到本机回环地址供本地开发连接。

`make start` 使用 `docker compose up -d --build --wait`；`--wait` 会等待所有 Compose healthcheck 变为 healthy。`make check` 再从宿主机经 Web 入口检查整条链路与 MySQL 种子数据，并直接执行 Redis `PING` 和 MongoDB 可写主节点检查。

## 7. 配置与扩展边界

- 模型、Agent、Mall Service、Redis、MongoDB、MySQL 账号密码和宿主机端口统一放在 `config/config.yaml`；Prompt 位于 `agent-service/prompts/*.md`。Compose 只读挂载实际 YAML、MongoDB 初始化脚本与 Prompt 目录，应用服务直接从 YAML 读取模型密钥、数据库和接口配置。Make 设置 `COMPOSE_DISABLE_ENV_FILE=1`，不会读取 `.env`，仓库也不提供 `.env.example`。
- `scripts/compose.py` 是 Docker 启动包装层：读取 YAML 后仅在 Compose 调用过程中提供 MySQL 初始化和端口映射所需的变量，避免依赖 `.env`；模型密钥不会传入 Compose。对已初始化的 MySQL 卷，它会生成被忽略的运行时同步 SQL，并挂载为 MySQL `--init-file`，使图形中心修改账号密码后重启即可幂等同步，不会删除业务数据卷。
- 根目录 `configure.py` 是跨平台 Tkinter 图形配置器，提供分页表单、逐字段说明、Docker/本地地址预设、模型连接测试、可用模型下拉列表、数值与 URL 校验和原子保存；数据库密码与各类接口端口也在这里维护。
- Web 不直接连接 MySQL；Agent Service 不直接连接 MySQL。
- 新业务 API 应继续放在 Mall Service，并由 Agent Service 通过只读或显式授权的工具调用。
- 当前已实现任意 OpenAI 兼容模型的多轮对话、商品推荐、只读订单查询、mock 写操作、共享会话存储和显式删除；鉴权、库存并发、真实支付、后台管理鉴权和跨实例同会话分布式锁仍属于后续阶段。
- 生产部署必须替换样例 MySQL 密码、限制数据库端口暴露，并在入口层增加 TLS 与鉴权。

