import py_compile

with open("tools/search_internal.py", "r", encoding="utf-8") as f:
    content = f.read()

# Find the SCHEMA end and insert _FULL_SELECT before the handler
schema_end = content.rfind('"required": ["query"],\n}')
if "_FULL_SELECT =" in content:
    print("_FULL_SELECT already present")
elif schema_end > 0:
    insert_pos = content.index('\n', schema_end) + 1
    # Skip to after the closing brace
    insert_pos = content.index('\n', insert_pos) + 1

    full_select = '''_FULL_SELECT = """
    SELECT
        id AS product_id,
        product_name,
        sub_product_name,
        category_name AS category,
        shop_name,
        CASE WHEN product_online = 1 THEN '上架' ELSE '下架' END AS status,
        product_price / 100 AS price,
        highest_price / 100 AS highest_price,
        lowest_price / 100 AS lowest_price,
        ABS(CAST(IFNULL(NULLIF(commission_rate, ''), '0') AS DECIMAL(10,2))) / 10000 AS captain_commission_rate,
        ABS(CAST(IFNULL(NULLIF(common_commission_rate, ''), '0') AS DECIMAL(10,2))) / 10000 AS common_commission_rate,
        ABS(CAST(IFNULL(NULLIF(service_rate, ''), '0') AS DECIMAL(10,2))) / 10000 AS service_rate,
        sales AS sales_volume_30d,
        dsr AS shop_rating,
        logistics_info,
        promotion_step AS spec_info,
        promotion_price,
        free_sample_condition,
        create_time AS shelf_time,
        shop_phone,
        cos_fee / 100 AS cost_price,
        payment_num,
        payment_amount / 100 AS payment_amount,
        settlement_num,
        settlement_amount / 100 AS settlement_amount,
        product_stock_num AS stock
"""
'''

    content = content[:insert_pos] + full_select + "\n" + content[insert_pos:]
    compile(content, "tools/search_internal.py", "exec")
    with open("tools/search_internal.py", "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Inserted _FULL_SELECT at position {insert_pos}")
else:
    raise SystemExit("Schema end not found")

py_compile.compile("tools/search_internal.py", doraise=True)
print("Compile OK")
