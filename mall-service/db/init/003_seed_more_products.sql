-- Add six more laptops so the recommendation rail demonstrates horizontal scrolling.
SET NAMES utf8mb4;

INSERT INTO products (
    id, category_id, sku, name, brand, summary, price, currency,
    cpu, gpu, memory_gb, storage_gb, screen_description,
    recommendation_label, recommendation_reason, attributes, status
) VALUES
(
    4, 1, 'MECHREVO-JGX-2026', '机械革命 极光X', '机械革命',
    '高刷新率屏幕和独立显卡，适合预算敏感的开发和游戏用户。', 7099.00, 'CNY',
    'i7-14650HX', 'RTX 4060', 32, 1024, '16 英寸 2.5K 180Hz',
    '预算优选', '比综合首选低 900 元，仍提供 32GB 内存和 RTX 4060。',
    JSON_OBJECT('weight_kg', 2.3, 'warranty_months', 24), 'active'
),
(
    5, 1, 'THUNDEROBOT-LR16-2026', '雷神 猎刃16', '雷神',
    '性能释放积极，适合同时运行开发工具与大型游戏。', 7299.00, 'CNY',
    'i7-14650HX', 'RTX 4060', 32, 1024, '16 英寸 2.5K 165Hz',
    '均衡备选', '价格与内存容量平衡，适合希望兼顾开发、多任务和游戏的用户。',
    JSON_OBJECT('weight_kg', 2.35, 'warranty_months', 24), 'active'
),
(
    6, 1, 'ACER-NITRO16-2026', '宏碁 暗影骑士·擎', '宏碁',
    '当前目录中价格最低的入门游戏本候选。', 6899.00, 'CNY',
    'i7-13650HX', 'RTX 4060', 16, 1024, '16 英寸 2.5K 165Hz',
    '入门高性价比', '价格最低，独立显卡与高刷屏齐全；内存为 16GB，重度多任务需考虑升级。',
    JSON_OBJECT('weight_kg', 2.5, 'warranty_months', 24), 'active'
),
(
    7, 1, 'ASUS-ROG-STRIX-2026', 'ROG 魔霸新锐 2026', '华硕',
    '强调性能释放、屏幕素质和机身质感的进阶选择。', 8999.00, 'CNY',
    'R9-8940HX', 'RTX 4060', 32, 1024, '16 英寸 2.5K 240Hz',
    '高端做工', '处理器多核性能更强，屏幕刷新率更高，适合重视综合体验的用户。',
    JSON_OBJECT('weight_kg', 2.2, 'warranty_months', 24), 'active'
),
(
    8, 1, 'MSI-KATANA16-2026', '微星 神影16 2026', '微星',
    '升级到 RTX 4070 的高性能游戏本候选。', 9299.00, 'CNY',
    'i7-14700HX', 'RTX 4070', 32, 1024, '16 英寸 2.5K 240Hz',
    '性能升级', 'RTX 4070 与更高规格处理器兼顾高画质游戏和较重的内容创作任务。',
    JSON_OBJECT('weight_kg', 2.45, 'warranty_months', 24), 'active'
),
(
    9, 1, 'DELL-G16-2026', '戴尔 游匣G16 2026', '戴尔',
    '兼顾游戏、创作和长时间桌面使用的 RTX 4070 机型。', 9499.00, 'CNY',
    'i7-14650HX', 'RTX 4070', 32, 1024, '16 英寸 2.5K 240Hz',
    '创作兼顾', '显卡与散热规格较高，适合游戏之外还需要视频剪辑或三维创作的用户。',
    JSON_OBJECT('weight_kg', 2.55, 'warranty_months', 24), 'active'
);

INSERT INTO product_images (
    id, product_id, url, alt_text, sort_order, is_primary
) VALUES
    (4, 4, '/assets/products/lenovo-y7000p.webp', '机械革命 极光X', 0, TRUE),
    (5, 5, '/assets/products/asus-tuf5-pro.webp', '雷神 猎刃16', 0, TRUE),
    (6, 6, '/assets/products/hp-omen-10.webp', '宏碁 暗影骑士·擎', 0, TRUE),
    (7, 7, '/assets/products/lenovo-y7000p.webp', 'ROG 魔霸新锐 2026', 0, TRUE),
    (8, 8, '/assets/products/asus-tuf5-pro.webp', '微星 神影16 2026', 0, TRUE),
    (9, 9, '/assets/products/hp-omen-10.webp', '戴尔 游匣G16 2026', 0, TRUE);
