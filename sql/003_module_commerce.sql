CREATE TABLE IF NOT EXISTS commerce_modules (
    module_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY COMMENT '客户端模块标识',
    display_name VARCHAR(100) NOT NULL COMMENT '模块名称',
    purchase_type ENUM('non_consumable', 'subscription') NOT NULL COMMENT '一次性解锁或订阅',
    default_price_cny_fen INT UNSIGNED NOT NULL DEFAULT 300 COMMENT '人民币参考价格，单位为分'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS commerce_products (
    product_id VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY COMMENT 'App Store Connect 商品 ID',
    module_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '该商品解锁的模块',
    FOREIGN KEY (module_key) REFERENCES commerce_modules (module_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS user_module_unlocks (
    environment VARCHAR(16) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT 'Apple 交易环境',
    original_transaction_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '原始购买交易 ID',
    product_id VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '购买时对应的 Apple 商品',
    user_id BINARY(16) NOT NULL COMMENT '购买者 UUID',
    purchased_at_ms BIGINT UNSIGNED NOT NULL COMMENT '购买时间（Unix 毫秒）',
    revoked_at_ms BIGINT UNSIGNED NULL COMMENT '撤销时间（Unix 毫秒），空值表示有效',
    signed_at_ms BIGINT UNSIGNED NOT NULL COMMENT '最近一次交易签名时间（Unix 毫秒）',
    PRIMARY KEY (environment, original_transaction_id),
    KEY ix_module_unlock_user (user_id),
    FOREIGN KEY (product_id) REFERENCES commerce_products (product_id),
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO commerce_modules (module_key, display_name, purchase_type, default_price_cny_fen)
VALUES
    ('theme_presets', '主题预设', 'non_consumable', 300),
    ('background_color', '键盘背景色', 'non_consumable', 300),
    ('background_image', '键盘背景图', 'non_consumable', 300),
    ('candidate_color', '候选词颜色', 'non_consumable', 300),
    ('translation_color', '译词颜色', 'non_consumable', 300),
    ('exam_tag_colors', '考试标签颜色', 'non_consumable', 300),
    ('learning', '学习功能', 'non_consumable', 1800),
    ('stats', '学习统计', 'subscription', 600),
    ('kaoyan', '考研词包', 'non_consumable', 1200),
    ('gaokao', '高考词包', 'non_consumable', 800),
    ('tem4', '专四词包', 'non_consumable', 1200),
    ('tem8', '专八词包', 'non_consumable', 1200),
    ('gre', 'GRE 词包', 'non_consumable', 1800)
ON DUPLICATE KEY UPDATE module_key = VALUES(module_key);
