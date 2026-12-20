import aiomysql, asyncio, os
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

async def main():
    u = os.environ.get("READONLY_DB_URL", "")
    if not u:
        raise SystemExit("FATAL: READONLY_DB_URL not set")
    from urllib.parse import urlparse, unquote
    p = urlparse(u)
    pool = await aiomysql.create_pool(
        host=p.hostname, port=p.port or 3306,
        user=unquote(p.username) if p.username else "",
        password=unquote(p.password) if p.password else "",
        db=p.path.lstrip("/"), charset="utf8mb4", minsize=1, maxsize=2)
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT COLUMN_NAME, DATA_TYPE, COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA='tzdb' AND TABLE_NAME='regimental_activity_seller' AND COLUMN_NAME IN ('update_time', 'create_time', 'product_online', 'deleted')")
            cols = await cur.fetchall()
            for c in cols: print(c)
            print("---")
            await cur.execute("SELECT MIN(update_time) as min_up, MAX(update_time) as max_up, COUNT(*) as total FROM regimental_activity_seller")
            r = await cur.fetchone()
            print(r)
            print("---")
            await cur.execute("SELECT COUNT(*) as cnt FROM regimental_activity_seller WHERE update_time >= DATE_SUB(NOW(), INTERVAL 1 DAY)")
            r = await cur.fetchone()
            print(f"Updated last 24h: {r}")
            await cur.execute("SELECT COUNT(*) as cnt FROM regimental_activity_seller WHERE update_time >= DATE_SUB(NOW(), INTERVAL 7 DAY)")
            r = await cur.fetchone()
            print(f"Updated last 7d: {r}")
            await cur.execute("SELECT MIN(update_time), MAX(update_time), COUNT(*) FROM regimental_seller_detail")
            r = await cur.fetchone()
            print(f"Detail: {r}")
            await cur.execute("SELECT MIN(create_time), MAX(create_time), COUNT(*) FROM regimental_goods_sku")
            r = await cur.fetchone()
            print(f"SKU: {r}")
    pool.close(); await pool.wait_closed()
asyncio.run(main())
