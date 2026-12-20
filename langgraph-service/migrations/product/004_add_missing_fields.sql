-- 004_add_missing_fields: 补齐 seller_snapshot 业务所需字段
-- 实际 ALTER 逻辑由 run_migrations.py 的 _ensure_product_schema() 执行
-- 此文件仅作为元数据标记，确保 migration 顺序正确
SELECT '004_add_missing_fields placeholder — actual ALTER handled by _ensure_product_schema()' AS info;
