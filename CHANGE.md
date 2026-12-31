# CHANGE

本文件用于记录 `my-mall` 的重要变更。每个变更条目包含日期、分支名与分支号。

## 2026-12-31 · 架构边界与持久化补全 · 分支号 `515e83ecd90dce9a32eafc17cd2082f4aa4a76d3`

本次变更整理 Web 与 Agent Service 的内部边界，补齐会话服务端组织信息、可恢复轮次、持久化购物车和顺序迁移机制，并用 DrawDB 兼容的 DBML 建立当前数据库设计源。

### Web 与 Agent 边界整理

- Web 根 `App.tsx` 只保留分享路径与工作台入口分流；工作台页面从约 2000 行降至约 500 行，只负责布局和功能组合。
- API 客户端统一移入 `web/src/api/`；聊天、商品、购物车、订单、会话、分享和状态页按功能进入 `web/src/features/`，通用 Markdown 渲染进入 `web/src/shared/`。
- 新增 `useWorkspaceChat`、`ChatPanel`、`useStorefront`、`StorefrontSidePanel`、`WorkspaceDialogs` 等边界，组件不再直接承担后端请求和领域映射。
- Agent 删除 `app/api/chat_controller.py`；FastAPI 路由只处理 HTTP/SSE 与错误转换，对话用例迁移到 `agent-service/app/chat/`，依赖方向固定为 `api → chat → agent_loop / tools / llm / storage`。
- 对外聊天路径、SSE 事件、欢迎语、缓存和归档契约保持兼容，并新增恢复、轮次、会话组织和购物车接口。

### 会话组织信息与中断恢复

- Agent MongoDB 的 `conversations` 新增服务端标题、分组、置顶时间和归档时间；新增 `conversation_folders` 保存空分组，`conversation_turns` 保存公开轮次与处理状态。
- 新增 `pending / streaming / completed / failed / cancelled` 轮次状态机；`turn_id` 兼作幂等键，已完成轮次重试直接返回原结果，不重复调用模型。
- Agent 启动时将遗留的处理中轮次标记为失败；Web 失败消息支持复用原 `turn_id` 重试，刷新后不会再永久显示“生成中”。
- 会话标题、重命名、置顶、归档、分组关系与空会话元数据均由服务端保存，浏览器 `localStorage` 仅作为体验缓存。
- `GET /v1/conversations`、`GET /v1/conversations/{id}`、`PUT/PATCH/DELETE /v1/conversations/{id}` 与 `conversation-folders` 接口共同支持会话列表、正文、组织和分组恢复。
- 公开恢复结果只包含问题、分析、答案、推荐商品、追问与状态，不暴露 reasoning、工具参数或工具原始输出；旧版归档继续通过函数结果解析恢复商品卡。
- Web 按 `conversationId` 保存最近 50 轮消息快照；页面启动时先本地恢复，再从 MongoDB 校准，并自动为旧版仅有标题的记录补齐会话 ID。

### 持久化购物车与多商品结算

- 新增 MySQL `carts` 和 `cart_items`：每个用户一条当前购物车，购物车行保存商品、数量与勾选状态，展示和结算均使用当前商品价格。
- 新增购物车查询、绝对值更新、删除、清空与结算接口；数量使用 `PUT`，网络重试不会重复累加。
- 购物车结算在一个事务内创建一个多商品 `unpaid` 订单，将 SKU、名称、单价与币种写入订单项快照，并只移除已结算商品。
- 订单新增 `(customer_id, idempotency_key)` 唯一约束；同一结算响应丢失后重试返回原订单，不重复下单。
- Web 新增购物车导航、移动端入口、商品详情“加入购物车”、数量和勾选控制、清空、小计与结算；订单列表、订单详情和收银台支持多商品订单。
- 登录体系按计划暂缓；当前仍使用 `customer_id=1` 的 mock 用户，后续接入登录时需将全部本地缓存改为按真实用户隔离。

### 数据库设计、状态模型与迁移

- 选用 DrawDB 兼容的 DBML 作为仓库内可可视化、可校验的设计源，新增 `doc/database.mysql.dbml` 与 `doc/database.agent.dbml`，两者均通过官方 `@dbml/cli` 转换校验。
- 新增 `doc/state-model.md`，登记业务状态、可恢复进度、体验状态和缓存状态的权威存储、生命周期、退出登录后行为、网络中断恢复与购物车/订单/轮次状态机。
- 新增顺序迁移 `mall-service/db/init/004_cart.sql` 与 Agent MongoDB 迁移 `agent-service/storage/init/002_conversation_state.js`。
- 新增 `scripts/mysql_migrations.py`；`make start/restart` 在 MySQL 健康后读取 `schema_migrations`，自动应用尚未记录的迁移。已有数据卷已成功升级到 `004_cart.sql`。
- `scripts/check.ps1` 与 `scripts/check.sh` 新增购物车存储检查；更新 README、架构、数据库、故障排查与状态模型文档。

### 本次验证

- Agent Service 测试全部通过，共 `34 passed`，覆盖归档与缓存、SSE、公开历史恢复、轮次幂等、会话元数据、空分组、空会话、显式删除与旧 SQLite 迁移。
- Mall Service 测试全部通过，共 `5 passed`，覆盖健康检查、商品筛选、收藏、购物车路由与配置。
- Web 执行 `npm run build` 与严格未使用项 TypeScript 检查通过，`/` 和 `/status` 两个入口保持独立产物。
- 两个 DBML 文件通过官方 `@dbml/cli` 校验，可导入 DrawDB。
- `make start`、`make restart` 与 `make check` 通过；MySQL 已应用 `004_cart.sql`，MongoDB 已创建轮次和分组集合并建立索引。
- 真实服务验证通过：购物车跨重启保留；同幂等键重复结算返回同一订单；多商品购物车可生成多商品订单且结算后清空购物车；会话标题/分组/置顶/归档、空分组和空会话可服务端持久化。
- 验证用购物车、订单、空会话和分组数据已清理；浏览器控制宿主不可用，因此未执行鼠标点击与截图级视觉验收。

### 对话导出与交付

- 使用项目 `codex-export` brief-only 导出器生成本线程记录 `codex_sessions/架构整理与持久化补全.md`。
- 已抽查元信息、分隔线和角色标题，确认仅导出真实用户消息与 Codex 最终回答，不包含 reasoning、commentary、工具调用、工具输出或环境注入。
- 提交与推送记录由本次中文提交完成。

## 2026-12-31 · 缓存持久化 · 分支号 `68c6c8e80dfc05fc18c606f641ec0a1ea73b8cf5`

本次变更把 Agent 会话从单一 SQLite 持久化升级为“Redis 可重建热缓存 + MongoDB 永久会话归档”，并补齐多文档事务、旧会话迁移、开场白缓存、用户显式删除与对应交互。

### Redis 热缓存与系统内容缓存

- `agent_data` 命名卷挂载到 Redis 的 `/data`，固定 `maxmemory-policy noeviction`，开启 AOF `appendfsync everysec` 与 RDB 快照。
- 用户会话 Redis 键不设置 TTL；Redis 数据丢失、缓存缺失或修订号不一致时，从 MongoDB 完整重建，不以缓存替代永久记录。
- 用户显式删除会话时调用 `DELETE /v1/conversations/{conversation_id}`，同时清理 MongoDB 归档与 Redis 热缓存。
- 开场白按模型、Prompt、温度、最大输出和切入角度生成缓存指纹，默认 TTL 为 24 小时；通用 `ContentCache` 支持后续系统内容配置 TTL。
- 开场白与两条冷启动问题共同写入 Redis；兼容旧的纯字符串缓存格式。
- 开场白使用 512–1024 Token 的独立预算；模型返回空正文等 `ModelBehaviorError` 时以较低温度重试一次，仍失败则返回本地正向开场白，不向用户暴露失败文案。

### MongoDB 永久会话归档

- 新增 `conversations` 与 `conversation_items` 集合：前者保存用户、Agent、模型、状态、序号、条数和修订号，后者按 `conversation_id + seq` 唯一索引逐条保存 Agents SDK JSON。
- 新增首个 MongoDB 初始化迁移 `agent-service/storage/init/001_agent_sessions.js`，提供集合 JSON Schema 校验及后台查询所需索引。
- Compose 以 `rs0` 单节点副本集运行 MongoDB；应用首次连接时完成副本集引导。
- 会话追加、`pop` 和删除在 MongoDB 多文档事务中提交，避免修订号、元数据和消息条目处于部分完成状态。
- 写入顺序固定为先提交 MongoDB，再更新 Redis；MongoDB 不可用时聊天请求明确失败，不生成后台不可见的会话。

### 旧 SQLite 会话迁移

- 新增 `agent-service/app/storage/legacy_migration.py`，启动时以只读方式读取 `/legacy-data/conversations.sqlite3`。
- 每个旧会话使用独立 MongoDB 事务导入，目标会话已存在时跳过；重复启动保持幂等，原 SQLite 文件不删除、不继续写入。
- 真实升级验证迁移了旧卷中的 16 个会话、209 条消息，无无效条目；重启后仍为 16/209。
- 旧 SQLite 没有用户身份字段，迁移会话的 `customer_id` 标记为 `0`，用于后台识别历史未归属会话。

### 开场白与前端交互

- 冷启动问题由服务端随开场白一起返回并缓存，直接显示在开场白消息之后；用户发言后自动收起。
- 底部栏只保留固定引导按钮“对比下”，仅在候选推荐商品超过 1 件时显示，不再重复冷启动问题或模型生成的下一步问题。
- 前端永久删除会话时同步调用 Agent Service 删除接口，并使用 `keepalive` 降低页面关闭导致请求丢失的概率。
- 桌面端启动时右侧栏默认关闭，不再在用户提问前自动弹出商品详情；只有用户主动点击商品或显式打开推荐功能时才展开。
- 开场白网络异常时改为积极、正向的本地引导文案，不再显示“开场白暂时没有生成成功”。

### 配置、部署、自检与文档

- `config/config.example.yaml` 与 `configure.py` 新增 Redis 地址、键前缀、连接超时、开场白 TTL、MongoDB 地址、数据库、副本集名称、迁移路径和缓存/归档宿主机端口说明。
- Compose 新增 `session-cache` 与 `session-archive` 服务，Agent Service 等待 Mall、Redis、MongoDB 健康后启动。
- `scripts/check.ps1` 与 `scripts/check.sh` 新增 Redis `PING` 和 MongoDB 可写主节点检查。
- 更新 `README.md`、`config/README.md`、`doc/architecture.md` 与 `doc/database.md`，记录拓扑、集合结构、Redis 键生命周期、删除规则、事务与迁移边界。

### 本次验证

- Agent Service 测试全部通过，共 `28 passed`，覆盖缓存重建与失效、修订号校验、Redis 故障降级、开场白缓存与重试、显式删除和 SQLite 幂等迁移。
- Web 执行 `npm run build` 通过，包含 TypeScript 类型检查与 Vite 生产构建。
- `configure.py` 与 `scripts/compose.py` 编译检查通过，`config/config.example.yaml` 配置校验无错误。
- `make start` 完成镜像重建与六个容器启动，所有健康检查通过。
- `make check` 通过：Web、Agent、Mall、MySQL 种子、根路径页面、`/status`、Redis `PING` 与 MongoDB 可写主节点均正常。
- 真实 Redis/MongoDB 集成验证通过：用户会话 TTL 为 `-1`、系统内容到期删除、缓存丢失后从 MongoDB 重建、修正版本校验和显式删除均符合预期。
- 真实事务验证通过：追加、`pop`、再次追加和删除后修订号及条目数量保持一致。
- 真实开场白接口验证通过：首次生成约 1.9 秒，缓存命中约 0.08 秒，Redis 值同时包含 `greeting` 与 `cold_start_questions`。
- 浏览器控制宿主不可用，未执行截图级视觉验收；前端响应结构与生产构建已通过代码和接口验证。

### 分支与交付

- 功能分支从 `feat/cache-persistence` 改名为中文分支 `缓存持久化`。
- 提交 `68c6c8e feat: add persistent session cache and archive` 已快进合入本地 `main`。
- 使用项目 `codex-export` brief-only 导出器生成 `codex_sessions/缓存持久化.md`，仅保留真实用户消息与 Codex 最终回答，并完成逐组配对检查。
- 本次变更记录、会话导出与公共说明提交后推送至 `origin/main`。

## 2026-12-31 · 流式输出+过程显示 · 分支号 `84089ed94ea08b8257006bb5092a0e9f2a8c730f`

本次变更把导购回答从“后端完整生成后再返回”升级为 SSE 实时输出，并把 Agent 的模型调用、工具调用与执行状态以不含内部接口信息的语义步骤实时展示在前端。

### 前端流式输出与执行过程

- 根路径工作台改由 `web/src/services/agent.ts` 的 `streamAgentMessage` 请求 `/api/agent/v1/chat/stream`，使用 `fetch + ReadableStream + TextDecoder` 解析 SSE，不再等待完整聚合响应。
- 收到 `delta` 后立即追加到当前轮的分析或结果字段，实时重新渲染 Markdown，并随内容增长自动滚动；收到 `done` 后再用最终 `ChatResponse` 校准分析、正文、商品卡与下一步问题。
- 支持 `step.started`、`step.completed`、`step.failed` 步骤事件，按步骤 `id` 更新前端状态；流式连接中断或超时时，会把仍处于运行中的步骤降级为未完成。
- 新增“执行过程”下拉面板 `StepTracker`，在回答生成中和生成结束后均可点击收起或展开，并在同一轮会话内保留用户选择。
- 执行步骤使用运行中动画、完成勾选和失败标记区分状态；面板提供 `aria-expanded`、`aria-controls`、键盘焦点样式与移动端自适应宽度。
- 移除原先直接根据 `tool_calls` 展示的工具轨迹胶囊，前端不再显示工具名、参数或底层接口。
- 流式生成部分失败时保留已收到的分析或正文，并在末尾补充错误提示，避免丢失已有输出。

### Agent Service 与 SSE 协议

- 新增 `POST /v1/chat/stream`，以 `text/event-stream` 返回 `meta`、`delta`、`step.started`、`step.completed`、`step.failed`、`done` 与 `error` 事件；原 `POST /v1/chat` 聚合 JSON 接口继续保留兼容。
- `AgentLoop.stream` 使用 OpenAI Agents SDK 的 `Runner.run_streamed` 消费模型流，并同时转发文本 delta、工具调用与工具输出。
- 新增 `app/stream_parser.py`，增量识别 `<analysis>`、`<result>` 与 `<next_questions>`，正确处理标签、关闭标签和 Markdown 代码围栏跨分块到达的情况；模型未遵守标签格式时，将正文直接作为结果通道流式输出。
- 只保留可公开的 `analysis` 与 `answer` 增量，`next_questions` 在 `done` 时统一返回；解析器通过仅保留潜在关闭标签后缀，减少首字展示延迟并避免把不完整标签泄露到前端。
- 新增 `app/step_summary.py`，把模型调用、商品检索、商品详情查看和订单查询概括为“正在理解你的需求”“正在检索商品”“已完成订单查询”等语义标签。
- `step.*` 事件只发送 `{ id, label }`，不发送工具名、工具参数、接口地址或内部错误；未知工具统一降级为“正在处理业务查询”。
- 根据 `response.created`、`response.completed`、`response.failed` 跟踪模型步骤，根据 `tool_called` 与 `tool_output` 跟踪工具步骤，并通过调用 ID 关联并行工具调用及其输出。
- 工具返回业务错误时标记 `step.failed`；流式执行异常时先关闭仍未完成的步骤，再发送 `error` 事件。
- SSE 响应设置 `Cache-Control: no-cache`、`X-Accel-Buffering: no` 与 `Connection: keep-alive`；模型未配置时仍在建立流之前返回 HTTP 503。

### 代理、测试与文档

- Nginx 的 `/api/agent/` 代理关闭 `proxy_buffering`、`proxy_request_buffering`、`proxy_cache` 与 `gzip`，保证 SSE 事件即时透传。
- 更新 `README.md` 与 `doc/architecture.md`，记录 SSE 事件协议、流式解析、步骤生命周期、前端折叠面板和代理缓冲配置。
- 新增 `agent-service/tests/test_stream_parser.py`，覆盖标签跨分块、代码围栏、无标签降级和不完整关闭标签不泄露等场景。
- 新增 `agent-service/tests/test_step_summary.py`，验证工具步骤使用语义标签且不泄露内部工具名。
- 扩展 `agent-service/tests/test_health.py`，覆盖流式接口的模型未配置 503、SSE 响应头、事件顺序、模型步骤、工具步骤、文本增量与最终响应。

### 对话导出与分支隔离

- 使用项目 `codex-export` 的 brief-only 导出器生成本线程记录 `codex_sessions/SSE与步骤展示.md`，仅包含真实用户消息与 Codex 最终回答。
- 抽查导出元信息、分隔线和正文标题，确认不包含 reasoning、commentary、工具调用、工具输出、system/developer 消息或环境注入内容。
- 更新 `codex_sessions/README.md`，登记 `流式输出+过程显示` 分支只保留 `SSE与步骤展示.md` 的规则。
- 仅提交 `codex_sessions/` 下的导出与隔离改动，提交为 `84089ed chore: 限定流式输出与过程显示分支会话`；当前分支只保留公共说明与新导出，`main` 继续保持汇总全部会话文件的规则。

### 本次验证

- Agent Service 测试全部通过，共 `20 passed`。
- Web 执行 `npm run build` 通过，包含 TypeScript 类型检查与 Vite 生产构建。
- Python `compileall` 与 `git diff --check` 通过。
- 使用假模型进行真实 HTTP SSE 冒烟测试：文本增量在生成过程中分批到达，`done` 在内容结束后到达，确认不是服务端汇总后一次返回。
- 使用真实 Agents SDK 流式链路验证步骤事件顺序为 `step.started → delta → step.completed → done`，步骤数据仅包含 `id` 与语义 `label`。
- 执行 `make start` 完成镜像重建并启动全部容器，四个服务与 MySQL 均通过健康检查。
- 执行 `make check` 通过，Web、Agent Service、Mall Service、MySQL 种子、根路径页面与 `/status` 页面均正常。
- 浏览器控制宿主不可用，未执行鼠标点击与截图级验收；折叠面板的状态切换、可访问性与响应式宽度已通过代码检查和前端生产构建验证。

## 2026-12-31 · 多轮对话 · 分支号 `3d977d175b2470ef8f11af6ee7a7cf152e39d0dd`

本次变更将项目从静态导购原型升级为可部署的多轮 Agent 导购工作台。

### 前端导购与多轮对话

- 根路径工作台接入 `/api/agent/v1/chat`，按 `conversation_id` 持续多轮追问。
- 接入 `/api/mall/v1/products`、收藏和订单接口，商品卡片来自 Mall Service，而不是写死在前端。
- 新增加载、错误和超时状态，供应商模型未配置时展示明确降级信息。
- AI 回答统一使用气泡展示，并按“公开需求分析 → 最终结果”两段输出。
- 新增独立 Markdown 渲染层 `web/src/components/AnswerRenderer.tsx`，安全渲染标题、粗体、列表、表格、代码、引用与链接，不执行模型返回的原始 HTML。
- 恩静消息下方展示模型生成的下一步问题气泡，点击后直接发送给 Agent。
- 新建且未发言的会话展示 2 条冷启动引导问题；用户发言后自动消失。
- 普通会话底部推荐栏只保留“对比下”；候选不足 2 款时隐藏。
- 商品推荐使用横向卡片轨道，鼠标位于轨道内时普通滚轮直接驱动横向滚动，并阻止页面继续纵滚。
- 各区域滚动条按所在背景配色：深色会话栏、浅色对话区、侧栏和商品轨道分别使用同色系颜色。
- 对比弹窗隐藏滚动条，将每个商品的图片、名称、价格、规格与推荐理由合并为一张圆角卡片。
- 对比弹窗点击商品后保持打开，同时在右侧刷新商品详情。
- 助手统一改名“恩静”，使用新头像，分享角色同步更新并兼容旧角色。
- 新会话开场白由模型实时生成，不再使用固定欢迎文案；等待时显示“稍等会，恩静马上为您服务”。
- 永久删除会真正从前端会话数组移除数据并重映射消息、会话 ID 与当前索引；会话列表写入 `localStorage`，刷新后不会恢复已删除会话。
- 删除硬编码示例会话，首次进入改为新空会话并按模型生成开场白。

### Agent Service

- 使用 OpenAI Agents SDK 的 `OpenAIChatCompletionsModel`、`Runner.run` 与 `SQLiteSession` 实现多轮 ReAct。
- 支持任意 OpenAI Chat Completions 兼容模型，不再绑定单个模型供应商。
- 模型 HTTP 适配独立到 `app/llm/`，Agent Service 路由控制层独立到 `app/api/`。
- `ChatController` 负责对话流程、模型配置校验、会话历史、Agent 调用、响应整理和错误处理。
- `AgentLoop` 负责 Reason → Act → Observe 循环。
- `Agent` 本体与业务工具分离，工具集中放在 `app/tools/`。
- Prompt 外置为 Markdown：导购 Prompt 与开场白 Prompt 分别存于 `prompts/shopping_agent.md`、`prompts/welcome_agent.md`。
- 新增 `POST /v1/welcome`，由独立且无工具的欢迎 Agent 生成每次不同的新会话开场白。
- 新增 `app/response_parser.py`，解析模型的结构化 `<analysis>`、`<result>`、`<next_questions>`；模型未遵守格式时提供安全降级。
- 商品工具默认随机返回 4 至 6 款候选；用户明确指定数量时按 `limit` 返回；候选不随机打乱，由模型按需求筛选。
- 后端不再把推荐商品硬截断为 3 款，模型提到多少商品就返回多少商品卡片。
- 新增商品检索、商品详情、订单列表三个只读工具，Agent 不直接访问 MySQL。
- 会话历史持久化到独立 SQLite 数据卷 `agent_data`。
- 关闭 Agents SDK tracing，避免向未配置的追踪服务发送运行数据。

### Mall Service 与 mock 数据

- 商品接口支持关键词、最高预算、最低内存和价格排序筛选。
- 新增收藏查询、添加、删除接口，以及订单删除接口。
- 商品种子从 3 款扩展到 9 款，新增顺序迁移 `003_seed_more_products.sql`，用于验证多商品卡片横向滚动。
- MySQL 连接由结构化的主机、端口、库名、用户名、用户密码和 root 密码组装，密码中的特殊字符自动 URL 编码。
- 保留商品、收藏、订单的 MySQL 事务与约束。

### 统一配置与图形化配置中心

- 配置集中到根目录 `config/`：
  - `config/config.yaml`：本机实际配置，可保存密钥，已被 Git 忽略。
  - `config/config.example.yaml`：无密钥示例模板。
- 删除 `.env`、`.env.example` 及自动复制脚本；应用不再读取 dotenv。
- 新增 `configure.py` 跨平台 Tkinter 图形配置中心，逐字段中文说明模型、Agent、Mall、MySQL、端口与 Prompt 配置。
- 配置中心支持模型连接测试：填写 API Key 与 Base URL 后请求 `/models`，成功后把可用模型填入下拉框。
- 配置中心支持 Docker Compose 与本地开发地址预设、数值范围校验、Prompt 文件存在性检查和原子保存。
- MySQL 密码、root 密码、数据库名、用户名、内部端口，以及 Web、Agent、Mall、MySQL 宿主机端口均可在界面配置。
- 新增 `scripts/compose.py`，启动前读取 YAML 生成 Compose 所需参数，不创建 `.env`。
- 对已初始化 MySQL 数据卷生成临时、已忽略的账号同步 SQL，通过 `--init-file` 自动同步配置中心中的用户名、密码和 root 密码，避免重新部署时 Mall Service 认证失败。
- Make 设置 `COMPOSE_DISABLE_ENV_FILE=1`，不会读取误创建的 dotenv 文件。

### 工程与文档

- 新增根目录 `CHANGE.md`，按日期、分支名和分支号记录重要变更。
- 使用项目 `codex-export` 对当前线程做增量导出，并通过角色段公共前缀去重后追加到 `codex_sessions/多轮对话.md`。
- 更新 Dockerfile、docker-compose.yml、README、架构文档、数据库文档与故障排查文档。
- 补齐 Agent、Mall、模型响应解析、工具默认数量和配置读取测试。
- 更新项目技能与 AGENTS 规则，使配置文件安全边界与当前实现一致。

### 本次验证

- 后端单元测试通过，包括 Agent、Mall、响应解析、搜索候选数与数据库密码编码。
- 前端 TypeScript 检查与 Vite 生产构建通过。
- 浏览器验证多轮对话、Markdown 渲染、模型开场白、分析/结果气泡、横向卡片滚轮、下拉模型、永久删除持久化、对比弹窗与右侧详情。
- `make check` 经 Web 入口验证 Web、Agent、Mall、MySQL 全部可用。
