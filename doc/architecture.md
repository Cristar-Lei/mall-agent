# 架构说明

## 1. 初始化目标

本仓库已完成可部署、可自检的三服务底座，并把 Figma Make「电商导购工作台」Demo 接入了多轮 Agent 与 mock 业务接口。当前验收面包括根路径工作台和 `/status`：

- 浏览器通过同源路径访问 Web。
- `/` 提供多轮导购工作台；`/status` 提供独立系统状态页。
- Web 通过反向代理访问 Agent Service 和 Mall Service。
- Mall Service 对 MySQL 执行真实查询后再返回健康状态。
- 三个服务和 MySQL 全部就绪时，`make check` 返回成功。

## 2. 服务拓扑

```mermaid
flowchart LR
    B[Browser<br/>/ Demo · /status] -->|HTTP :3000| W[web<br/>React + Vite + Nginx]
    W -->|/api/agent/*| A[agent-service<br/>FastAPI + OpenAI Agents SDK]
    W -->|/api/mall/*| M[mall-service<br/>FastAPI + SQLAlchemy]
    A -.->|MALL_SERVICE_URL| M
    M -->|PyMySQL| D[(MySQL 8.4<br/>my_mall)]
    A -.->|DeepSeek Chat Completions<br/>仅配置密钥后| O[DeepSeek]
```

### web

- Vite 使用多 HTML 入口：`index.html` 构建根路径 Figma Make Demo，`status.html` 构建独立状态页，两者互不引入对方的全局 CSS。
- 开发态：Vite 提供 `/`、`/status`、`/healthz` 和代理；预览态包含相同路由改写。
- 容器态：多阶段镜像将两个入口和公共图片资源放入 Nginx，Nginx 将 `/status` 映射到 `status.html`。
- 根路径工作台保留 Figma Make 的会话、商品、收藏、订单、分享与响应式交互，并通过服务层调用 Agent Service 和 Mall Service。
- 聊天请求携带 `conversation_id`；回答中的 `products` 映射为可点击商品卡，`tool_calls` 显示本轮查询过的业务工具。
- 商品、收藏、订单和模拟付款调用 Mall Service；商品图片随 Web 静态资源提供。
- `/api/agent/` 代理到 `agent-service:8001`，并去掉 `/api/agent` 前缀。
- `/api/mall/` 代理到 `mall-service:8002`，并去掉 `/api/mall` 前缀。
- 浏览器只访问 Web 同源地址，不保存后端主机名，也不需要后端 CORS。

### agent-service

- Uvicorn 监听 `8001`。
- `agent-service/config/agent.yaml` 提供运行配置；`app/agent.py` 只负责装配 `agents.Agent`，不创建模型 HTTP 客户端，也不内嵌 Prompt 或工具实现。不强制要求模型密钥，因此基础设施可以先独立启动和自检。
- `app/api/` 是 FastAPI 后端路由控制层：`router.py` 汇总路由，`system_routes.py` 提供健康接口，`chat_routes.py` 接收 `/v1/chat`，`chat_controller.py` 管理对话流程和 `SQLiteSession`、调用 `AgentLoop`、组织响应。`main.py` 不再定义业务路由。
- `app/llm/` 是模型 HTTP 边界：`chat_model.py` 根据 YAML 模型配置创建 `AsyncOpenAI` 客户端，并返回 Agents SDK 的 `OpenAIChatCompletionsModel`。`agent.py` 只接收构造后的模型对象，不直接引用 OpenAI/DeepSeek HTTP 客户端。
- YAML 提供 provider、模型名、Base URL、温度、输出上限与超时；`api_key` 是 `${DEEPSEEK_API_KEY}` 占位符，实际值只从进程环境或本地 `.env` 取得。
- `/health` 返回 API、Agents SDK 运行时、供应商、模型名和密钥配置状态。
- `/v1/chat` 在未配置 `DEEPSEEK_API_KEY` 时返回 503；配置后由 `app/agent_loop.py` 中的 `AgentLoop` 调用 `Runner.run`，每次运行携带 `ShoppingContext` 与 `SQLiteSession`。
- Agent Loop 使用 `Runner.run` 完成 ReAct 过程：模型推理并选择最终回答或工具调用，SDK 执行工具，工具观察结果写回会话，再继续推理直到最终回答或 `runtime.max_turns`。
- ReAct 中模型调用最终经由 `app/llm/chat_model.py` 构造的模型对象发起 HTTPS 请求；真实网络传输由 OpenAI SDK 的 `AsyncOpenAI` 客户端承担，业务层不直接拼接模型请求 URL 或请求体。
- `app/tools/` 是工具边界：`shopping.py` 定义 `search_products`、`get_product_details`、`list_orders`，`mall_client.py` 封装对 Mall Service 的 HTTP 调用。工具只读，不直接访问 MySQL，也不提供下单或支付写权限。
- Prompt 位于 `prompts/shopping_agent.md`，YAML 的 `agent.instructions_file` 指向该 Markdown 文件；`agent.py` 启动时读取并传给 Agent，Prompt 修改不需要改 Python 代码。
- SQLite 会话文件默认是 `agent-service/data/conversations.sqlite3`，Compose 中位于 `agent_data` 卷的 `/data/conversations.sqlite3`。客户端传入的旧历史只用于首次初始化空会话。

### mall-service

- Uvicorn 监听 `8002`。
- 使用 SQLAlchemy 与 PyMySQL 连接 MySQL 8.4。
- `/health` 每次都执行 `SELECT VERSION()` 与 `SELECT DATABASE()`，不是静态存活响应。
- 已提供商品关键词/预算/内存筛选与排序、收藏增删查、订单创建/查询/模拟付款/删除等 mock 接口。
- 商品与订单表继续使用 MySQL 8.4、SQLAlchemy 和 `DECIMAL` 金额；Agent Service 的会话 SQLite 与该业务库完全分离。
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
  "provider": "deepseek",
  "model": "deepseek-chat",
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

页面入口为 `http://localhost:3000/`，源码位于 `web/src/`：

- `App.tsx`：多轮导购对话、商品推荐、商品详情、收藏、订单、收银台与对比弹窗。
- `Conversations.tsx`：会话置顶、分组、归档、批量操作、重命名和删除。
- `Share.tsx` 与 `shareCard.ts`：会话选择、链接、二维码和微信分享卡片。
- `services/agent.ts` 与 `services/mall.ts`：同源 Agent/Mall API 客户端与类型。
- `index.css`：从 Figma Make 包恢复的 Tailwind/设计样式。
- `public/0.webp`、`1.webp`、`2.webp` 与 `public/assets/products/*`：三款笔记本图片；后者与 MySQL 种子中的图片 URL 对齐。

页面首次加载时请求 `/api/mall/v1/products`、收藏和订单；发送或追问时请求 `/api/agent/v1/chat`。Mall Service 不可用时，商品区保留内置演示数据并明确显示降级提示。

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
- 若 Agent Service 在线但未配置 DeepSeek 密钥，启动状态仍为在线，页面会提示模型对话不可用。

## 6. Docker 部署

`docker-compose.yml` 定义四个服务：

| 服务 | 内部端口 | 主机端口（默认） | 依赖 |
| --- | --- | --- | --- |
| mysql | 3306 | 3306 | 无 |
| mall-service | 8002 | 8002 | mysql healthy |
| agent-service | 8001 | 8001 | mall-service healthy |
| web | 80 | 3000 | agent、mall healthy |

容器位于同一个 bridge 网络 `my-mall`。MySQL 数据保存在命名卷 `mysql_data`，Agent 会话保存在命名卷 `agent_data`；两者互不共享，Web 与 Agent 均不直接连接 MySQL。

`make start` 使用 `docker compose up -d --build --wait`；`--wait` 会等待所有 Compose healthcheck 变为 healthy。`make check` 再从宿主机经 Web 入口检查整条链路与 MySQL 种子数据。

## 7. 配置与扩展边界

- 模型与运行参数以 `agent-service/config/agent.yaml` 为主，Prompt 位于 `agent-service/prompts/*.md`；Compose 只读挂载这两个目录，密钥和部署环境差异通过 `.env`/环境变量注入，样例见 `.env.example`。
- Web 不直接连接 MySQL；Agent Service 不直接连接 MySQL。
- 新业务 API 应继续放在 Mall Service，并由 Agent Service 通过只读或显式授权的工具调用。
- 当前已实现 DeepSeek 多轮对话、商品推荐、只读订单查询和 mock 写操作；鉴权、库存并发、真实支付与跨实例会话存储仍属于后续阶段。
- 生产部署必须替换样例 MySQL 密码、限制数据库端口暴露，并在入口层增加 TLS 与鉴权。

