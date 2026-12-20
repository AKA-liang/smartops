"""Full sync cloud -> local, batch size 500 with commit per batch."""
import aiomysql, asyncio, os, sys, time
from dotenv import load_dotenv
from urllib.parse import urlparse, unquote
load_dotenv()

BATCH = 500


def _require_env(key: str) -> str:
    val = os.environ.get(key)
    if not val:
        is_prod = os.environ.get("ENV", "").lower() == "production" or os.environ.get("NODE_ENV", "").lower() == "production"
        if is_prod:
            raise RuntimeError(f"{key} is required in production. Set it via environment or .env file.")
        raise RuntimeError(f"{key} is not set. Copy .env.example to .env and fill in the required values.")
    return val

async def sync_seller(cloud_pool, local_pool):
    print("[1/3] seller_snapshot...")
    async with cloud_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, product_id, product_name, sub_product_name, category_name, "
                "shop_name, shop_id, product_online, deleted, product_price, highest_price, "
                "lowest_price, cos_fee, product_stock_num, commission_rate, "
                "common_commission_rate, service_rate, sales, payment_num, payment_amount, "
                "settlement_num, settlement_amount, dsr, logistics_info, product_img, "
                "activity_name, free_sample, free_sample_condition, data_from, "
                "update_time, create_time "
                "FROM regimental_activity_seller WHERE deleted=0"
            )
            rows = await cur.fetchall()
    total = len(rows)
    print(f"  Fetched {total} rows")

    cols = ["id","product_id","product_name","sub_product_name","category_name",
            "shop_name","shop_id","product_online","deleted","product_price",
            "highest_price","lowest_price","cos_fee","product_stock_num",
            "commission_rate","common_commission_rate","service_rate","sales",
            "payment_num","payment_amount","settlement_num","settlement_amount",
            "dsr","logistics_info","product_img","activity_name","free_sample",
            "free_sample_condition","data_from","update_time","create_time"]
    placeholders = ",".join(["%s"] * len(cols))
    sql = f"REPLACE INTO seller_snapshot ({','.join(cols)}) VALUES ({placeholders})"

    async with local_pool.acquire() as conn:
        for i in range(0, total, BATCH):
            batch = rows[i:i+BATCH]
            vals = [tuple(r.get(c) for c in cols) for r in batch]
            async with conn.cursor() as cur:
                await cur.executemany(sql, vals)
                await conn.commit()
            if i % 10000 == 0:
                print(f"  {min(i+BATCH, total)}/{total}")
    print(f"  Done: {total}")

async def sync_detail(cloud_pool, local_pool):
    print("[2/3] detail_snapshot...")
    async with cloud_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT product_id, base_info, shop_info, brand_info, "
                "comment_info, promotion_info, coupon_info, presell_info, "
                "rights_info, logistics_info, month_sale_data, update_time "
                "FROM regimental_seller_detail"
            )
            rows = await cur.fetchall()
    total = len(rows)
    print(f"  Fetched {total} rows")

    dcols = ["product_id","base_info","shop_info","brand_info","comment_info",
             "promotion_info","coupon_info","presell_info","rights_info",
             "logistics_info","month_sale_data","update_time"]
    dplaceholders = ",".join(["%s"] * len(dcols))
    dsql = f"INSERT INTO detail_snapshot ({','.join(dcols)}) VALUES ({dplaceholders}) ON DUPLICATE KEY UPDATE base_info=VALUES(base_info),shop_info=VALUES(shop_info),brand_info=VALUES(brand_info),comment_info=VALUES(comment_info),promotion_info=VALUES(promotion_info),coupon_info=VALUES(coupon_info),presell_info=VALUES(presell_info),rights_info=VALUES(rights_info),logistics_info=VALUES(logistics_info),month_sale_data=VALUES(month_sale_data),update_time=VALUES(update_time)"

    async with local_pool.acquire() as conn:
        for i in range(0, total, BATCH):
            batch = rows[i:i+BATCH]
            vals = [tuple(r.get(c) for c in dcols) for r in batch]
            async with conn.cursor() as cur:
                await cur.executemany(dsql, vals)
                await conn.commit()
            if i % 10000 == 0:
                print(f"  {min(i+BATCH, total)}/{total}")
    print(f"  Done: {total}")

async def sync_sku(cloud_pool, local_pool):
    print("[3/3] sku_snapshot...")
    async with cloud_pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT seller_id, product_id, sku, price, stock, status, update_time "
                "FROM regimental_goods_sku"
            )
            rows = await cur.fetchall()
    total = len(rows)
    print(f"  Fetched {total} rows")

    scols = ["seller_id","product_id","sku","price","stock","status","update_time"]
    splaceholders = ",".join(["%s"] * len(scols))
    ssql = f"INSERT INTO sku_snapshot ({','.join(scols)}) VALUES ({splaceholders}) ON DUPLICATE KEY UPDATE sku=VALUES(sku),price=VALUES(price),stock=VALUES(stock),status=VALUES(status),update_time=VALUES(update_time)"

    async with local_pool.acquire() as conn:
        for i in range(0, total, BATCH):
            batch = rows[i:i+BATCH]
            vals = [tuple(r.get(c) for c in scols) for r in batch]
            async with conn.cursor() as cur:
                await cur.executemany(ssql, vals)
                await conn.commit()
            if i % 10000 == 0:
                print(f"  {min(i+BATCH, total)}/{total}")
    print(f"  Done: {total}")

async def main():
    readonly_db_url = os.environ.get("READONLY_DB_URL")
    if not readonly_db_url:
        print("FATAL: READONLY_DB_URL not set", file=sys.stderr); sys.exit(1)
    u = urlparse(readonly_db_url)
    cloud = await aiomysql.create_pool(
        host=u.hostname, port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1, maxsize=3, autocommit=False, connect_timeout=15,
    )
    local = await aiomysql.create_pool(
        host="127.0.0.1", port=3307,
        user=os.environ.get("LOCAL_CACHE_DB_USER", "root"),
        password=_require_env("LOCAL_CACHE_DB_PASS"),
        db="ecommerce",
        minsize=1, maxsize=3, autocommit=False,
    )

    t0 = time.time()
    await sync_seller(cloud, local)
    await sync_detail(cloud, local)
    await sync_sku(cloud, local)

    cloud.close(); await cloud.wait_closed()
    local.close(); await local.wait_closed()
    print(f"\nTotal: {time.time()-t0:.0f}s")

asyncio.run(main())


