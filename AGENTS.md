# AGENTS.md

本文件约束在本仓库工作的 Codex/其他编码代理。

## 项目定位

`my-mall` 是「智选 Agent」电商导购工作台的 monorepo。当前阶段已完成可部署的三服务底座、MySQL mock 业务库、根据 `code.zip` 复原的根路径 Figma Make Demo，以及独立 `/status` 页面。

## 目录职责

- `web/`：React + TypeScript + Vite；`index.html`/`App.tsx` 是根路径 Figma Make Demo，`status.html`/`status-main.tsx` 是独立 `/status` 页面；容器中由 Nginx 托管并反向代理内部 API。
- `agent-service/`：Python + FastAPI + OpenAI Agents SDK + Uvicorn；负责导购 Agent。
- `mall-service/`：Python + FastAPI + SQLAlchemy + Uvicorn；负责 mock 商品/订单，只有此服务访问 MySQL。
- `config/`：根目录统一配置目录；`config.example.yaml` 为无密钥模板，`config.yaml` 为本机实际运行配置且已被忽略。
- `configure.py`：根目录图形化配置程序；字段必须提供面向新手的中文说明，实际密钥只能写入被忽略的 `config/config.yaml`。
- `doc/`：架构、数据库和长期设计说明。结构性变更必须同步更新。
- `.skills/`：仓库内项目技能。`codex-export` 固定 brief-only，禁止增加输出工具调用/中间过程的模式。
- `codex_sessions/`：导出的真实用户与 Codex 最终回答，不存放会话原始 JSONL。
- `scripts/`：跨平台安装、自检和测试脚本。

## 必须遵守的工程规则

1. Web 不得直接连接 MySQL；Agent Service 不得绕过 Mall Service 直接连接 MySQL。
2. 浏览器请求统一走同源 `/api/agent/*`、`/api/mall/*`；Nginx 与 Vite 代理规则必须保持等价。
3. `/` Demo 与 `/status` 必须继续保持独立 HTML 入口和独立 CSS，避免 Figma Make 的 Tailwind/全局样式影响状态页。
4. 不在代码、日志、文档或导出对话中写入真实密钥。本地实际密钥只进入被忽略的 `config/config.yaml`，不得进入示例模板、Git 或导出文件。
5. 健康接口成功响应的公共字段保持 `status: "ok"` 和 `service`；`/status` 和 `scripts/check.*` 依赖这些契约。
6. Agent Service 在 `config/config.yaml` 未配置 `model.api_key` 时必须仍能启动并通过基础设施健康检查；只有实际模型调用返回 503。
7. Mall Service `/health` 必须真实探测 MySQL，不能改成只返回静态 `ok`。
8. 删除容器使用 `make stop`；`make reset` 会删除本地 MySQL 卷，除非用户明确要求，否则不要执行。
9. 修改 Compose 服务、端口、健康检查或配置字段时，同时更新 `config/config.example.yaml`、`configure.py` 字段说明、README 和相关 doc。

## 数据库规则

- 使用 `database-schema-design` 技能所要求的规则：至少 3NF、显式主键/外键、外键索引、`NOT NULL`、边界合理的 `VARCHAR`、状态 `CHECK`、审计时间。
- 金额只用 `DECIMAL`，不得使用浮点类型；MySQL 时间继续使用 UTC `TIMESTAMP(6)`。
- 结构化核心字段不得退化成 EAV 或塞进 JSON；只有非核心扩展项才能进入 `products.attributes`。
- 已应用迁移不原地改写。结构变化新增顺序 SQL 迁移文件并更新 `doc/database.md`。
- 修改 SQLAlchemy 模型时必须与 `mall-service/db/init/*.sql` 保持一致。

## 常用命令

```bash
make start       # Docker Compose 构建、启动并等待 healthy
make check       # 经 Web 入口检查 web、agent-service、mall-service、MySQL 种子
make ps
make logs
make stop
make test        # 本地依赖存在时构建 Web 并跑两个 Python 服务测试
```

Windows 与 macOS 的自动分发见 `Makefile`；也可显式使用 `make check-win` / `make check-mac`。

## 修改后的最低验证

- Python 变化：在对应服务运行 `pytest`，并检查导入/类型明显错误。
- Web 变化：`npm run build`。
- Compose、Nginx 或健康接口变化：`make start` 后执行 `make check`。
- `/` Demo 变化：至少验证桌面/移动布局、商品图片加载、对比弹窗、收藏、下单和会话切换。
- `/status` 变化：至少检查加载、三服务在线、一个服务离线时的降级状态和键盘焦点。

## Codex 对话导出

导出本项目对话时必须使用：

```bash
node .skills/codex-export/scripts/export.mjs "$CODEX_THREAD_ID" codex_sessions/<name>.md
```

PowerShell：

```powershell
node .skills/codex-export/scripts/export.mjs $env:CODEX_THREAD_ID codex_sessions/<name>.md
```

导出器只允许：

- 真实 `role=user` 消息；
- `role=assistant` 且 `phase=final_answer`（兼容旧格式 `channel=final`）的回答。

文件头必须写入 `session_meta` 中的 Session ID、本地时间、Source、Workspace 和 Model，并使用：

```markdown
## 👤 User
## 🤖 Codex
```

作为仅有的两种正文标题。不得包含 reasoning、commentary、工具调用、工具输出、system/developer、环境注入或 AGENTS 指令。导出后必须打开文件抽查。

