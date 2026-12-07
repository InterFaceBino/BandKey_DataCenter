-- Preserve the deployed tables and their foreign keys while standardizing catalog names.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW module_catalog AS
SELECT module_key AS module_code, display_name, purchase_type, default_price_cny_fen
FROM commerce_modules;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW module_skus AS
SELECT product_id AS sku_code, module_key AS module_code
FROM commerce_products;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW module_bundle_members AS
SELECT bundle_key AS bundle_code, module_key AS module_code
FROM commerce_bundle_modules;
