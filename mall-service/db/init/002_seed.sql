-- Seed data mirrors the three laptop recommendations in the Figma Make prototype.
SET NAMES utf8mb4;

INSERT INTO categories (id, parent_id, name, slug, status)
VALUES (1, NULL, '游戏本', 'gaming-laptops', 'active');

INSERT INTO products (
    id, category_id, sku, name, brand, summary, price, currency,
    cpu, gpu, memory_gb, storage_gb, screen_description,
    recommendation_label, recommendation_reason, attributes, status
) VALUES
(
    1, 1, 'LEN-Y7000P-2026', '联想 拯救者 Y7000P', '联想',
    '兼顾代码编译、Docker 多任务与 3A 游戏体验。', 7999.00, 'CNY',
    'i7-14650HX', 'RTX 4060', 32, 1024, '16 英寸 2.5K 165Hz',
    '综合首选', '多核性能强，编译和多任务处理更快，兼顾大型游戏。',
    JSON_OBJECT('weight_kg', 2.4, 'warranty_months', 24), 'active'
),
(
    2, 1, 'ASUS-TUF5P-2026', '华硕 天选 5 Pro', '华硕',
    '与首选相近的核心配置，价格更低。', 7499.00, 'CNY',
    'R9-7940HX', 'RTX 4060', 32, 1024, '16 英寸 2.5K 165Hz',
    '高性价比', '同样配备 32GB 内存和 RTX 4060，比首选省 500 元。',
    JSON_OBJECT('weight_kg', 2.2, 'warranty_months', 24), 'active'
),
(
    3, 1, 'HP-OMEN10-2026', '惠普 暗影精灵 10', '惠普',
    '更高规格独显与高刷新率屏幕，面向游戏优先用户。', 8499.00, 'CNY',
    'i7-14650HX', 'RTX 4070', 32, 1024, '16.1 英寸 2.5K 240Hz',
    '游戏优选', '显卡性能更强，适合高画质 3A 游戏和高刷新率竞技游戏。',
    JSON_OBJECT('weight_kg', 2.3, 'warranty_months', 24), 'active'
);

INSERT INTO product_images (
    id, product_id, url, alt_text, sort_order, is_primary
) VALUES
    (1, 1, '/assets/products/lenovo-y7000p.webp', '联想 拯救者 Y7000P', 0, TRUE),
    (2, 2, '/assets/products/asus-tuf5-pro.webp', '华硕 天选 5 Pro', 0, TRUE),
    (3, 3, '/assets/products/hp-omen-10.webp', '惠普 暗影精灵 10', 0, TRUE);

INSERT INTO customers (id, email, display_name, status)
VALUES (1, 'demo@my-mall.local', '演示用户', 'active');

