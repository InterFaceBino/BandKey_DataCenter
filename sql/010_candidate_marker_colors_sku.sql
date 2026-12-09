INSERT INTO commerce_modules (module_key, display_name, purchase_type, default_price_cny_fen)
VALUES ('candidate_marker_colors', '候选词标记颜色', 'non_consumable', 300)
ON DUPLICATE KEY UPDATE display_name = VALUES(display_name),
                        purchase_type = VALUES(purchase_type),
                        default_price_cny_fen = VALUES(default_price_cny_fen);

INSERT INTO commerce_products (product_id, module_key)
VALUES ('com.bandkey.candidate_marker_colors', 'candidate_marker_colors')
ON DUPLICATE KEY UPDATE product_id = commerce_products.product_id;

-- The iOS full bundle includes all customization modules.
INSERT INTO commerce_bundle_modules (bundle_key, module_key)
VALUES ('full_bundle', 'candidate_marker_colors')
ON DUPLICATE KEY UPDATE bundle_key = VALUES(bundle_key);
