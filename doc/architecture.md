# 架构说明

## 1. 初始化目标

本仓库先建立可部署、可自检的三服务底座，再逐步承接 Figma Make「电商导购工作台」的业务页面。当前里程碑的核心验收面是 `/status`：

- 浏览器通过同源路径访问 Web。
- Web 通过反向代理访问 Agent Service 和 Mall Service。
- Mall Service 对 MySQL 执行真实查询后再返回健康状态。
- 三个服务和 MySQL 全部就绪时，`make check` 返回成功。

## 2. 服务拓扑

```mermaid
flowchart LR
    B[Browser<br/>/status] -->|HTTP :3000| W[web<br/>React + Vite + Nginx]
    W -->|/api/agent/*| A[agent-service<br/>FastAPI + OpenAI Agents SDK]
    W -->|/api/mall/*| M[mall-service<br/>FastAPI + SQLAlchemy]
    A -.->|MALL_SERVICE_URL| M
    M -->|PyMySQL| D[(MySQL 8.4<br/>my_mall)]
    A -.->|OpenAI API<br/>仅配置密钥后| O[OpenAI]
```

### web

- 开发态：Vite 提供 `/status`、`/healthz` 和代理。
- 容器态：多阶段镜像将静态资源放入 Nginx。
- `/api/agent/` 代理到 `agent-service:8001`，并去掉 `/api/agent` 前缀。
- `/api/mall/` 代理到 `mall-service:8002`，并去掉 `/api/mall` 前缀。
- 浏览器只访问 Web 同源地址，不保存后端主机名，也不需要后端 CORS。

### agent-service

- Uvicorn 监听 `8001`。
- 启动时构造 `agents.Agent`，不强制要求 OpenAI 密钥，因此基础设施可以先独立启动和自检。
- `/health` 返回 API、Agents SDK 运行时、模型名和密钥配置状态。
- `/v1/chat` 在未配置 `OPENAI_API_KEY` 时返回 503；配置后调用 `Runner.run`。
- 后续通过工具函数访问 Mall Service，不直接访问 MySQL。

### mall-service

- Uvicorn 监听 `8002`。
- 使用 SQLAlchemy 与 PyMySQL 连接 MySQL 8.4。
- `/health` 每次都执行 `SELECT VERSION()` 与 `SELECT DATABASE()`，不是静态存活响应。
- 已提供商品查询、订单创建和 mock 支付接口，足以验证 ORM 映射、约束、种子数据和事务写入。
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
  "version": "0.1.0",
  "environment": "development",
  "checks": {
    "api": "ok",
    "agents_sdk": "ok",
    "mall_service_configured": "ok"
  },
  "agent_runtime": "ready",
  "model": "gpt-4.1-mini",
  "openai_configured": false
}
```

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

## 4. `/status` 页面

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
- 若 Agent Service 在线但未配置 OpenAI 密钥，启动状态仍为在线，页面会提示模型对话不可用。

## 5. Docker 部署

`docker-compose.yml` 定义四个服务：

| 服务 | 内部端口 | 主机端口（默认） | 依赖 |
| --- | --- | --- | --- |
| mysql | 3306 | 3306 | 无 |
| mall-service | 8002 | 8002 | mysql healthy |
| agent-service | 8001 | 8001 | mall-service healthy |
| web | 80 | 3000 | agent、mall healthy |

容器位于同一个 bridge 网络 `my-mall`。MySQL 数据保存在命名卷 `mysql_data`。

`make start` 使用 `docker compose up -d --build --wait`；`--wait` 会等待所有 Compose healthcheck 变为 healthy。`make check` 再从宿主机经 Web 入口检查整条链路与 MySQL 种子数据。

## 6. 配置与扩展边界

- 所有部署值通过环境变量注入，样例见 `.env.example`。
- Web 不直接连接 MySQL；Agent Service 不直接连接 MySQL。
- 后续真实业务 API 应放在 Mall Service，并由 Agent Service 通过工具调用。
- OpenAI 对话、商品推荐、会话持久化、鉴权、支付与库存应分阶段加入，不在初始化阶段伪装成已完成能力。
- 生产部署必须替换样例 MySQL 密码、限制数据库端口暴露，并在入口层增加 TLS 与鉴权。

