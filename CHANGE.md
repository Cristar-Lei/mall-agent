# CHANGE

本文件用于记录 `my-mall` 的重要变更。每个变更条目包含日期、分支名与分支号。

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
