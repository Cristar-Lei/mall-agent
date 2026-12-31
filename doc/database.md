# 数据库设计说明

## 1. 使用的技能与设计结论

本次结构查找并使用了 [`secondsky/claude-skills` 中的 `database-schema-design`](https://www.skills.sh/secondsky/claude-skills/database-schema-design) 技能，并读取了其规范化、关系、数据类型、约束和错误目录参考。落地规则如下：

结构可视化与评审使用 [DrawDB](https://github.com/drawdb-io/drawdb) 兼容的 DBML 设计源：

- `doc/database.mysql.dbml`：Mall Service 的 MySQL 关系模型与状态约束。
- `doc/database.agent.dbml`：Agent Service 的 MongoDB 文档模型、轮次状态和索引。
- 两个文件均通过官方 `@dbml/cli` 语法校验，可直接导入 DrawDB/dbdiagram.io；运行时 DDL/校验器仍以迁移文件为准。

- 目标范式为 3NF；仅在业务确实需要不可变历史时保留受控快照。
- 每张表都有主键、明确的外键动作和 `created_at` / `updated_at`。
- 金额使用 `DECIMAL(12,2)`，不使用 `FLOAT`；数量使用无符号整数并加 `CHECK`。
- 状态使用有界的 `VARCHAR` + `CHECK`，不使用难以演进的 MySQL `ENUM`。
- 所有外键必须有可用索引；联合索引的最左前缀覆盖外键时不再重复创建。
- MySQL 使用 `TIMESTAMP(6)` 保存 UTC，容器和数据库会话固定 UTC。
- 常用或必须查询的参数使用结构化列；只有真正可扩展、非核心过滤的附加信息才放 `JSON`。
- 不使用 EAV 产品属性表，不存储逗号分隔的订单商品 ID。

DDL 位于：

- `mall-service/db/init/001_schema.sql`
- `mall-service/db/init/002_seed.sql`

## 2. 实体关系

```mermaid
erDiagram
    CATEGORIES ||--o{ CATEGORIES : "parent_id"
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--o{ PRODUCT_IMAGES : has
    CUSTOMERS ||--o{ FAVORITES : owns
    PRODUCTS ||--o{ FAVORITES : saved_as
    CUSTOMERS ||--o| CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    PRODUCTS ||--o{ CART_ITEMS : selected_as
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : referenced_by
    ORDERS ||--o{ ORDER_STATUS_HISTORY : records
    CUSTOMERS o|--o{ ORDER_STATUS_HISTORY : changes
```

## 3. 表设计

| 表 | 职责 | 关键约束 |
| --- | --- | --- |
| `categories` | 层级商品分类 | `slug` 唯一；自关联父类 `ON DELETE SET NULL` |
| `products` | 商品主数据与推荐理由 | `sku` 唯一；价格非负；状态检查；分类外键 `RESTRICT` |
| `product_images` | 商品图片有序列表 | `(product_id, sort_order)` 唯一；随商品级联删除 |
| `customers` | mock 用户 | 邮箱唯一；状态检查 |
| `favorites` | 用户与商品多对多收藏 | `(customer_id, product_id)` 唯一；两外键均级联删除 |
| `carts` | 每个用户唯一的当前购物车 | `customer_id` 唯一；`version` 乐观并发令牌 |
| `cart_items` | 购物车商品、数量与勾选状态 | `(cart_id, product_id)` 唯一；数量 1–99；不保存价格快照 |
| `orders` | 订单头与金额快照 | 订单号唯一；总金额非负；状态检查；用户外键 `RESTRICT` |
| `schema_migrations` | 已应用顺序 SQL 迁移 | `version` 唯一；避免已有数据卷重复执行迁移 |
| `order_items` | 订单行 | 同单同商品唯一；单价非负；数量至少 1；随订单级联 |
| `order_status_history` | 订单状态审计轨迹 | 前后状态均在允许集合；用户删除时 `SET NULL` |

### 初始商品

种子数据包含 Figma Make 原型中的三款机型，以及后续新增的六款 mock 机型：

1. 联想 拯救者 Y7000P — ¥7,999
2. 华硕 天选 5 Pro — ¥7,499
3. 惠普 暗影精灵 10 — ¥8,499
4. 机械革命 极光X — ¥7,099
5. 雷神 猎刃16 — ¥7,299
6. 宏碁 暗影骑士·擎 — ¥6,899
7. ROG 魔霸新锐 2026 — ¥8,999
8. 微星 神影16 2026 — ¥9,299
9. 戴尔 游匣G16 2026 — ¥9,499

演示用户为 `demo@my-mall.local`。初始化不创建订单，订单由 Mall Service 的 mock 接口写入。

## 4. 规范化与有意的快照

### 3NF

- 商品分类通过 `category_id` 外键关联，不在商品表重复分类名称。
- 用户邮箱只保存在 `customers`，不在订单表复制。
- 订单与商品的多值关系拆成 `order_items`，满足 1NF。
- 状态变更独立记录在 `order_status_history`，避免在订单表单值堆叠日志。

### 订单快照

`order_items.sku`、`product_name`、`unit_price`、`currency` 是交易发生时的事实快照。它们看似与 `products` 重复，但商品改名或调价后，历史订单必须保持原成交信息，因此这里是有意的不可变业务快照，而不是为了查询性能做的提前反规范化。

`orders.total_amount` 保存下单时确认的应付总额。未来接入优惠、运费或税费后，该字段仍是订单结算依据；商品当前价格只用于新订单计算。

### 可扩展属性

`products.attributes` 只用于非核心、可能变化的扩展项，例如重量和保修月数。CPU、GPU、内存、硬盘、屏幕、价格和推荐理由是原型明确要筛选/展示的核心字段，因此都是独立的有类型列。

## 5. 索引与访问模式

| 访问模式 | 使用索引 |
| --- | --- |
| 按父分类读取子分类 | `idx_categories_parent_id` |
| 按分类读取在售商品 | `idx_products_category_status` |
| 在售商品按价格排序 | `idx_products_status_price` |
| 商品按主键取图片且按顺序展示 | `uq_product_images_order` 的左前缀 `product_id` |
| 用户收藏列表 | `uq_favorites_customer_product` 的左前缀 `customer_id` |
| 商品被哪些用户收藏 | `idx_favorites_product_id` |
| 用户当前购物车 | `uq_carts_customer` |
| 购物车商品按购物车读取 | `uq_cart_items_cart_product` 的左前缀 `cart_id` |
| 商品被哪些购物车引用 | `idx_cart_items_product_id` |
| 用户订单按状态和创建时间读取 | `idx_orders_customer_status` |
| 结算幂等重试 | `uq_orders_customer_idempotency` |
| 订单行按订单读取 | `uq_order_items_order_product` 的左前缀 `order_id` |
| 商品被哪些订单引用 | `idx_order_items_product_id` |
| 订单状态历史时间线 | `idx_order_status_history_order` |
| 某用户引起的历史变更 | `idx_order_status_history_customer` |

## 6. 约束与删除策略

- 分类删除时子分类保留并把 `parent_id` 置空；仍有商品引用的分类不能删除。
- 商品图片、收藏、订单行、状态历史属于依赖数据，随聚合根 `CASCADE`。
- 删除用户时购物车及购物车项级联删除；删除商品时移除对应购物车项。
- 已被订单引用的商品使用 `RESTRICT`，避免删除后破坏交易语义。
- 已有订单的用户使用 `RESTRICT`，不在当前 mock 阶段级联删除交易记录。
- 订单状态历史的操作者可以为空，用户删除时使用 `SET NULL`，保留历史。
- `CHECK` 在数据库层再次校验价格、数量、金额、排序号与状态，不能只依赖 API/Pydantic。

## 7. 初始化与迁移

MySQL 官方镜像只会在 **空数据卷首次初始化** 时执行 `docker-entrypoint-initdb.d` 中的脚本。

- 查看表和种子数据：`make start` 后访问 `/api/mall/v1/products`。
- 重建本地空库：`make reset` 会删除 `mysql_data` 卷，属于破坏性操作，仅在明确需要清空本地 mock 数据时使用。
- 结构变更方式：新增 `004_xxx.sql` 等顺序迁移；不要依赖修改已应用过的 `001_schema.sql` 自动升级旧数据卷。
- `scripts/mysql_migrations.py` 在 `make start` / `make restart` 成功启动 MySQL 后读取 `schema_migrations`，按文件名顺序执行尚未记录的迁移；`001`–`003` 视为旧数据卷基线，不重复执行。每个新迁移必须可安全重复执行，并在完成后记录版本。
- Agent 多轮对话不存入 Mall Service 的 MySQL。Agent 领域使用 Redis 热缓存与 MongoDB 永久会话归档，迁移脚本位于 `agent-service/storage/init/001_agent_sessions.js`。MySQL 的会话与业务模型仍保持当前 3NF 设计。

## 8. Agent 会话归档与缓存

### 存储职责

- **MongoDB `my_mall_agent`** 是永久源数据，保存后台查看、恢复上下文所需的完整 Agents SDK 会话条目。Compose 使用 `rs0` 单节点副本集；追加、`pop` 和删除都在多文档事务中提交元数据与条目，避免计数、修订号与实际消息不一致。事务提交成功后才更新 Redis。
- **Redis** 是低延迟热缓存。用户会话不设置 TTL，Redis 固定 `maxmemory-policy noeviction`，因此不会因缓存容量压力自动淘汰；Redis 配置 AOF `appendfsync everysec` 和 RDB 快照。即使 Redis 数据丢失或需要扩容，也能从 MongoDB 重建用户上下文。
- **开场白与其他系统内容**只保存在 Redis，按 `session_cache.welcome_ttl_seconds` 设置 TTL。它们不是用户数据，过期后按需重新调用模型，不写入永久会话归档。

### MongoDB 集合

`conversations` 每个会话一条元数据文档：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `_id` | string | 会话 ID，也是 Agents SDK 的 `session_id` |
| `customer_id` | int | 用户编号，供后台按用户查看 |
| `agent` / `provider` / `model` | string | 产生会话的 Agent 与模型配置 |
| `status` | `"active"` | 会话状态；用户显式删除时直接删除文档，不保留该会话的软删除副本 |
| `title` / `folder` | string/null | 服务端保存的标题与当前分组 |
| `pinned_at` / `archived_at` | UTC BSON date/null | 置顶和归档时间；时间存在即处于对应状态 |
| `next_seq` | int64 | 下一条会话条目的单调序号，由 `$inc` 原子分配 |
| `item_count` | int64 | 条目数量，便于后台分页和展示 |
| `revision` | int64 | 每次追加批次递增，便于识别缓存版本与新写入 |
| `created_at` / `updated_at` | UTC BSON date | 创建与最后写入时间 |

`conversation_items` 为每条 Agents SDK 条目保存一条 JSON 文档，避免单文档数组逼近 16 MB 上限或每次追加都重写整段会话：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `_id` | string UUID | 条目主键 |
| `conversation_id` | string | 所属会话，与 `conversations._id` 逻辑关联 |
| `seq` | int64 | 会话内顺序号，与 `conversation_id` 组成唯一索引 |
| `item_type` | string | `type` 或 `role` 的快速筛选摘要 |
| `payload_json` | string | 原始 Agents SDK JSON 对象，保持工具调用、结果与消息结构 |
| `created_at` | UTC BSON date | 条目写入时间 |

`conversation_turns` 保存可公开、可恢复且有幂等键的对话轮次：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `_id` | string | 客户端 `turn_id`，兼作幂等键 |
| `conversation_id` / `customer_id` | string / int | 所属会话与用户 |
| `status` | string | `pending / streaming / completed / failed / cancelled` |
| `question` / `analysis` / `answer` | string | 公开问题与结构化回答 |
| `products` / `next_questions` / `tool_calls` | array | 推荐商品与公开追问；不保存 reasoning 或工具原始参数 |
| `error_detail` | string/null | 中断或失败提示 |
| `created_at` / `updated_at` | UTC BSON date | 审计时间 |

`conversation_folders` 以 `(customer_id, name)` 唯一索引保存空分组，防止仅创建而未分配会话的分组在刷新后消失。

首次初始化脚本和 `ensure_schema()` 创建以下索引：

- `uq_items_conversation_seq(conversation_id, seq)`：唯一约束，并支持按会话顺序恢复完整上下文。
- `idx_conversations_customer_updated(customer_id, updated_at)`：后台按用户查看最近会话。
- `idx_conversations_updated(updated_at)`：后台按时间巡检。
- `idx_items_created(created_at)`：按时间做备份、归档或审计扫描。
- `idx_turns_conversation_created(conversation_id, created_at)`：恢复一个会话的有序轮次。
- `idx_turns_status_updated(status, updated_at)`：启动时识别被服务重启中断的 `pending/streaming` 轮次。
- `uq_folders_customer_name(customer_id, name)`：空分组名称唯一。

MongoDB 首次初始化使用 `$jsonSchema` 校验必填字段、类型、非负计数和状态范围。与应用启动时的索引检查一致；结构演进必须新增 `002_*.js` 迁移，不修改已发布的 `001_agent_sessions.js`。

### Redis 键与生命周期

- `{key_prefix}:session:{conversation_id}`：用户会话热缓存，值为 `{revision, items}` JSON，不设置 TTL。每次读取会用 MongoDB 的轻量修订号校验；若写入后进程中断、缓存缺失或版本不一致，就从 MongoDB 重建完整数组，避免长期提供陈旧上下文。
- `{key_prefix}:content:welcome:{fingerprint}:{angle_index}`：系统生成的开场白，值为规范化文本，设置开场白 TTL。指纹包含 Agent 名、模型 provider/model 与欢迎 Prompt；模型或 Prompt 改动后自然产生新缓存。
- 后续系统内容复用 `{key_prefix}:content:{namespace}:...` 约定，而且必须显式传入 TTL；用户会话不得复用该系统内容写入入口。

缓存写入失败不阻断聊天读取 MongoDB，也不把未缓存误报为永久写入成功；MongoDB 写入失败时聊天请求直接失败，避免产生后台不可见的会话。

### 删除规则

- 普通读取、模型调用、Redis 重启、缓存缺失和内存压力都不删除用户会话。
- 只有用户在前端确认“永久删除”后调用 `DELETE /v1/conversations/{conversation_id}`，才在同一事务内删除 MongoDB 会话元数据、原始条目、公开轮次，并清理 Redis 热缓存。
- 开场白和系统内容没有永久归档，由 Redis TTL 到期自动删除。
- `make reset` 删除本地 `mysql_data`、`agent_data`、`agent_sessions` 三个卷，属于明确的手动开发重置，不是业务自动清理。

## 9. 已知边界

- 这是 mock 业务库，不包含登录密码哈希、收货地址、库存、优惠券和真实支付流水；登录体系将在 Agent 主要能力稳定后单独接入。
- 订单金额使用应用层 `Decimal` 计算后写入；接入高并发库存后应增加库存预留、幂等键和乐观锁版本列。
- 当前没有真实商品图片文件；种子图片 URL 为后续前端资源预留路径，不影响健康检查。
- 旧版本留在 `agent_data` 卷中的 `conversations.sqlite3` 会在 Agent 启动时以只读方式逐会话导入 MongoDB，每个会话使用独立事务，目标会话已存在时跳过。迁移可重复执行，源文件不会被删除或继续写入；旧库没有用户身份字段，导入会话的 `customer_id` 为 `0`。

完整的状态归属、退出/刷新/重启行为和网络中断规则见 [state-model.md](./state-model.md)。

