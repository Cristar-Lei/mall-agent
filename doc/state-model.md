# 状态归属与恢复模型

本文是“什么状态应该保存、存在哪里、重启或断线后如何恢复”的共同约定。目录和表结构可以演进，但新增功能必须先在本文登记状态归属，不能把业务状态只放在 React 内存或浏览器 `localStorage`。

## 1. 基本原则

- 业务事实以服务端数据库为唯一权威源。
- 退出登录只结束身份会话，不删除订单、收藏、购物车和已归档会话。
- Redis、浏览器消息快照和 React 内存都只是缓存；清空后必须能从权威存储恢复。
- 结构化核心字段使用明确列/文档字段，不放入一个包揽全部状态的 `state_json`。
- 状态使用有界值、数据库约束和明确转换规则；未知能力不能偷偷改变状态。
- 登录体系尚未实现。当前 `customer_id=1` 是演示用户，后续接入登录时所有持久化和本地缓存键都必须改为真实 `user_id`。

## 2. 状态归属

| 状态 | 类别 | 权威存储 | 刷新/重启后 | 退出登录后 | 说明 |
| --- | --- | --- | --- | --- | --- |
| 会话正文与工具上下文 | 业务状态 | Agent MongoDB `conversation_items` | 保留并恢复 | 保留 | 供 Agents SDK 重建上下文，不直接暴露 reasoning |
| 会话标题、置顶、归档、分组关系 | 业务状态 | Agent MongoDB `conversations` | 保留并恢复 | 保留 | 浏览器记录只做缓存 |
| 空分组定义 | 业务状态 | Agent MongoDB `conversation_folders` | 保留并恢复 | 保留 | 用户新建但暂未放入会话的分组 |
| 对话轮次进度与最终结果 | 可恢复进度 | Agent MongoDB `conversation_turns` | 保留；中断轮次置为失败 | 保留 | `turn_id` 兼作幂等键 |
| 商品、分类、图片 | 业务主数据 | Mall MySQL | 保留 | 保留 | Mall Service 独占访问 |
| 收藏 | 用户业务状态 | Mall MySQL `favorites` | 保留 | 保留 | 唯一约束保证重复请求无副作用 |
| 购物车与勾选状态 | 用户业务状态 | Mall MySQL `carts` / `cart_items` | 保留 | 保留 | 当前价格实时读取商品表 |
| 订单、订单项、订单状态历史 | 交易事实 | Mall MySQL | 保留 | 保留 | 订单项保存成交时不可变快照 |
| 当前选中会话、面板、未发送草稿 | 体验恢复状态 | 当前为 `localStorage` | 本机可恢复 | 登录实现后清理并隔离到用户 | 不属于业务事实 |
| 流式 token、loading、弹窗、toast | 运行状态 | React 内存 | 不恢复 | 不恢复 | 可从轮次状态与最终结果重建 |
| Agent 会话热缓存 | 可重建缓存 | Redis | 可丢失并重建 | 可由用户显式删除 | 不设 TTL，但不能当唯一数据源 |
| 浏览器消息快照 | 离线加速缓存 | `localStorage` | 先展示，再用服务端校准 | 登录实现后按用户隔离 | 丢失不影响业务事实 |

## 3. 对话轮次状态机

MongoDB `conversation_turns` 的状态：

```text
pending → streaming → completed
                    ↘ failed
                    ↘ cancelled
failed / cancelled → streaming（同一 turn_id 重试）
```

- 客户端每次发送生成 `turn_id`。
- 服务端先建立 `pending`，调用模型前切换为 `streaming`。
- 模型和工具完成后保存结构化结果并切换为 `completed`。
- 已完成的 `turn_id` 再次到达时直接返回原结果，不再调用模型。
- 浏览器断开连接时尝试记录 `cancelled`；Agent 重启时，遗留的 `pending/streaming` 会被标记为 `failed`。
- `GET /v1/conversations/{id}` 会合并历史归档与轮次记录，因此刷新后能区分完成、处理中和中断的回复。
- Agents SDK 的原始上下文仍保存在 `conversation_items`，公开结果单独保存在 `conversation_turns`，两端职责分离，不向浏览器暴露工具参数或 reasoning。

## 4. 会话组织状态

- `conversations.title`：默认取首条用户问题，用户重命名后覆盖。
- `conversations.folder`：当前分组名；`null` 表示未分组。
- `conversations.pinned_at`：非空即置顶，取消时置空，保留原始创建时间。
- `conversations.archived_at`：非空即归档，取消时置空。
- `conversation_folders`：保存空分组名称，避免用户新建分组后刷新消失。
- 用户显式永久删除会话时，MongoDB 在事务中同时删除元数据、原始条目、公开轮次和 Redis 热缓存；普通归档与读取不会删除内容。

## 5. 购物车与订单状态

### 购物车

- 每个用户只有一条当前购物车 `carts`，`customer_id` 唯一。
- `cart_items` 保存 `product_id`、`quantity`、`is_selected`，不保存价格快照；展示价和结算价来自当前 `products.price`。
- 数量范围为 1–99，`(cart_id, product_id)` 唯一。重复添加使用绝对数量 `PUT`，网络重试不会重复累加。
- `carts.version` 是并发修改令牌，每次添加、改数量、勾选、删除、结算都会递增。
- 商品归档后保留购物车行，但结算时明确拒绝并提示下架商品。

### 下单与幂等

- 购物车只结算 `is_selected=true` 且在售的商品。
- 一次结算创建一个多商品订单和一个 `unpaid` 初始状态，订单项复制 SKU、商品名、单价和币种快照。
- 浏览器为一次结算生成 `idempotency_key`，失败重试复用同一个键；`orders(customer_id, idempotency_key)` 唯一。
- 结算成功后从购物车删除已结算商品，保留未勾选商品。

订单状态图：

```text
draft → unpaid → paid → shipped → completed
                  ↘ cancelled
paid / shipped → refunded
```

当前 mock 接口只使用 `unpaid → paid`；状态列和历史表已为后续物流、取消和退款保留。

## 6. 浏览器缓存约定

- `my-mall-conversations-v2`：会话列表、`conversationId`、`clientId` 与少量体验信息。
- `my-mall-conversation-messages-v1`：按 `conversationId` 保存最近 50 轮消息快照。
- 页面启动顺序：本地快照立即展示 → 请求 Agent 会话摘要 → 补齐服务端分组/标题/归档 → 请求会话正文 → 用服务端记录校准。
- 本地快照中的 `loading` 轮次在恢复时标记为中断失败，不能永久显示“生成中”。
- 接入登录后，这两个键必须包含用户作用域，退出登录时清理体验缓存；服务端业务记录保持不变。

## 7. 重启与网络中断检查清单

| 场景 | 预期行为 |
| --- | --- |
| 页面刷新 | 会话与消息从本地快照立即出现，再与服务端对齐；购物车、收藏、订单从服务端加载 |
| `make stop` / `make start` | MySQL、MongoDB 卷保留；所有业务状态恢复 |
| Redis 丢失 | 会话缓存从 MongoDB 重建；开场白可重新生成 |
| Agent 在回复中重启 | 遗留 `streaming` 轮次变为 `failed`，刷新后不会永久 loading |
| 聊天请求重试 | 相同 `turn_id` 已完成时返回原响应，不重复调用模型 |
| 购物车结算响应丢失 | 重试相同 `idempotency_key` 返回原订单，不重复创建订单 |
| 退出登录（登录上线后） | 本地体验缓存清理；订单、收藏、购物车、会话和归档保留并按新登录状态读取 |
| 用户显式删除 | 只有明确的删除操作才移除对应业务数据 |
