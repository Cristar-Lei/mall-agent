# 数据库设计说明

## 1. 使用的技能与设计结论

本次结构查找并使用了 [`secondsky/claude-skills` 中的 `database-schema-design`](https://www.skills.sh/secondsky/claude-skills/database-schema-design) 技能，并读取了其规范化、关系、数据类型、约束和错误目录参考。落地规则如下：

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
| `orders` | 订单头与金额快照 | 订单号唯一；总金额非负；状态检查；用户外键 `RESTRICT` |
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
| 用户订单按状态和创建时间读取 | `idx_orders_customer_status` |
| 订单行按订单读取 | `uq_order_items_order_product` 的左前缀 `order_id` |
| 商品被哪些订单引用 | `idx_order_items_product_id` |
| 订单状态历史时间线 | `idx_order_status_history_order` |
| 某用户引起的历史变更 | `idx_order_status_history_customer` |

## 6. 约束与删除策略

- 分类删除时子分类保留并把 `parent_id` 置空；仍有商品引用的分类不能删除。
- 商品图片、收藏、订单行、状态历史属于依赖数据，随聚合根 `CASCADE`。
- 已被订单引用的商品使用 `RESTRICT`，避免删除后破坏交易语义。
- 已有订单的用户使用 `RESTRICT`，不在当前 mock 阶段级联删除交易记录。
- 订单状态历史的操作者可以为空，用户删除时使用 `SET NULL`，保留历史。
- `CHECK` 在数据库层再次校验价格、数量、金额、排序号与状态，不能只依赖 API/Pydantic。

## 7. 初始化与迁移

MySQL 官方镜像只会在 **空数据卷首次初始化** 时执行 `docker-entrypoint-initdb.d` 中的脚本。

- 查看表和种子数据：`make start` 后访问 `/api/mall/v1/products`。
- 重建本地空库：`make reset` 会删除 `mysql_data` 卷，属于破坏性操作，仅在明确需要清空本地 mock 数据时使用。
- 结构变更方式：新增 `003_xxx.sql` 等迁移并按顺序执行；不要依赖修改已应用过的 `001_schema.sql` 自动升级旧数据卷。
- Agent 多轮对话不存入 Mall Service 的 MySQL；Agent Service 使用 OpenAI Agents SDK 的 `SQLiteSession`，在独立的 `agent_data` 卷中保存会话。该数据属于 Agent 领域，避免跨服务写同一业务表。SQLite 会话由 SDK 管理，不是业务表结构迁移；MySQL 的会话与业务模型仍保持当前 3NF 设计。

## 8. 已知边界

- 这是 mock 业务库，不包含登录密码哈希、收货地址、库存、优惠券和真实支付流水。
- 订单金额使用应用层 `Decimal` 计算后写入；接入高并发库存后应增加库存预留、幂等键和乐观锁版本列。
- 当前没有真实商品图片文件；种子图片 URL 为后续前端资源预留路径，不影响健康检查。

