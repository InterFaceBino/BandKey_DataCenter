-- AceType App Store Connect non-consumables.
INSERT INTO commerce_products (product_id, module_key)
SELECT CONCAT('com.bandkey.', module_key), module_key
FROM commerce_modules
WHERE purchase_type = 'non_consumable'
  AND module_key IN (
    'theme_presets', 'background_color', 'background_image', 'candidate_color',
    'translation_color', 'exam_tag_colors', 'learning', 'stats', 'kaoyan',
    'gaokao', 'tem4', 'tem8', 'gre', 'full_bundle'
  )
ON DUPLICATE KEY UPDATE product_id = commerce_products.product_id;
