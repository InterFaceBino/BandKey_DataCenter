CREATE TABLE IF NOT EXISTS commerce_bundle_modules (
    bundle_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '买断包标识',
    module_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT '买断包包含的模块',
    PRIMARY KEY (bundle_key, module_key),
    KEY ix_bundle_module (module_key),
    FOREIGN KEY (bundle_key) REFERENCES commerce_modules (module_key),
    FOREIGN KEY (module_key) REFERENCES commerce_modules (module_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

UPDATE commerce_modules
SET purchase_type = 'non_consumable',
    default_price_cny_fen = 300,
    display_name = CASE module_key
        WHEN 'learning' THEN '错词复习'
        WHEN 'stats' THEN '一周重点'
        ELSE display_name
    END
WHERE module_key IN (
    'theme_presets', 'background_color', 'background_image', 'candidate_color',
    'translation_color', 'exam_tag_colors', 'learning', 'stats',
    'kaoyan', 'gaokao', 'tem4', 'tem8', 'gre'
);

INSERT INTO commerce_modules (module_key, display_name, purchase_type, default_price_cny_fen)
VALUES ('full_bundle', '全量买断包', 'non_consumable', 2800)
ON DUPLICATE KEY UPDATE purchase_type = VALUES(purchase_type),
                        default_price_cny_fen = VALUES(default_price_cny_fen);

INSERT INTO commerce_bundle_modules (bundle_key, module_key)
VALUES
    ('full_bundle', 'theme_presets'), ('full_bundle', 'background_color'),
    ('full_bundle', 'background_image'), ('full_bundle', 'candidate_color'),
    ('full_bundle', 'translation_color'), ('full_bundle', 'exam_tag_colors'),
    ('full_bundle', 'learning'), ('full_bundle', 'stats'),
    ('full_bundle', 'kaoyan'), ('full_bundle', 'gaokao'), ('full_bundle', 'tem4'),
    ('full_bundle', 'tem8'), ('full_bundle', 'gre')
ON DUPLICATE KEY UPDATE bundle_key = VALUES(bundle_key);
