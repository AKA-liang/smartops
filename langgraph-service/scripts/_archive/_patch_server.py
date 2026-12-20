import re

with open(r"C:\liangtao\opencode\Yewu\langgraph-service\server.py", "r", encoding="utf-8") as f:
    content = f.read()

# 1. Add local cache pool before /product endpoint
local_pool_code = """

# ---- Local cache pool (mysql-readonly container) ----
_local_cache_pool = None

async def get_local_cache_pool():
    global _local_cache_pool
    if _local_cache_pool is None:
        _local_cache_pool = await aiomysql.create_pool(
            host="127.0.0.1", port=3307,
            user=os.environ.get("LOCAL_CACHE_DB_USER", "root"),
            password=os.environ.get("LOCAL_CACHE_DB_PASS", "root_pass"),
            db="ecommerce",
            minsize=1, maxsize=3, autocommit=True,
            connect_timeout=3, pool_recycle=3600,
        )
        logger.info("local_cache_pool_ready")
    return _local_cache_pool

"""

# Insert before @app.get("/product/...")
content = content.replace(
    '@app.get("/product/{product_id}")',
    local_pool_code + '@app.get("/product/{product_id}")'
)

# 2. Modify the product endpoint to check cache first
old_start = '''async def get_product_detail(product_id: int):
    """Fetch full product detail from 3 tables for copy tool."""
    import json as _json

    pool = await get_readonly_pool()

    # 1) Seller main table
    seller = await pool.query_one(
        "SELECT * FROM regimental_activity_seller WHERE id = %s AND deleted = 0",
        (product_id,),
    )
    if not seller:
        raise HTTPException(404, "商品不存在或已删除")'''

new_start = '''async def get_product_detail(product_id: int):
    """Fetch product detail with local cache read-through."""
    import json as _json

    # Check local cache first
    try:
        local_pool = await get_local_cache_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT data_json FROM product_cache WHERE id = %s",
                    (product_id,),
                )
                row = await cur.fetchone()
        if row:
            return _json.loads(row["data_json"])
    except Exception:
        pass

    # Cache miss: query cloud
    pool = await get_readonly_pool()

    seller = await pool.query_one(
        "SELECT * FROM regimental_activity_seller WHERE id = %s AND deleted = 0",
        (product_id,),
    )
    if not seller:
        raise HTTPException(404, "商品不存在或已删除")'''

content = content.replace(old_start, new_start)

# 3. Add cache write after building the result
old_return = '''    return {
        "product_id": product_id,
        "basic": basic,
        "price": price,
        "commission": commission,
        "sales": sales,
        "supplier": supplier,
        "logistics": logistics,
        "promotion": promotion,
        "images": images,
        "sku": sku_data,
        "has_detail": detail is not None,
        "has_sku": len(sku_data) > 0,
    }'''

new_return = '''    result = {
        "product_id": product_id,
        "basic": basic,
        "price": price,
        "commission": commission,
        "sales": sales,
        "supplier": supplier,
        "logistics": logistics,
        "promotion": promotion,
        "images": images,
        "sku": sku_data,
        "has_detail": detail is not None,
        "has_sku": len(sku_data) > 0,
    }

    # Save to local cache (non-fatal on failure)
    try:
        local_pool = await get_local_cache_pool()
        async with local_pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "REPLACE INTO product_cache (id, data_json) VALUES (%s, %s)",
                    (product_id, _json.dumps(result, ensure_ascii=False)),
                )
    except Exception:
        pass

    return result'''

content = content.replace(old_return, new_return)

with open(r"C:\liangtao\opencode\Yewu\langgraph-service\server.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Patches applied")
