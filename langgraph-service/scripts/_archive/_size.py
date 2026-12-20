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
        db=p.path.lstrip("/"), charset="utf8mb4",
        minsize=1, maxsize=2, autocommit=True, connect_timeout=10,
    )
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            # Table sizes
            await cur.execute("""
                SELECT 
                    TABLE_NAME,
                    TABLE_ROWS,
                    ROUND(DATA_LENGTH/1024/1024, 1) AS data_mb,
                    ROUND(INDEX_LENGTH/1024/1024, 1) AS index_mb,
                    ROUND((DATA_LENGTH + INDEX_LENGTH)/1024/1024, 1) AS total_mb
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = 'tzdb'
                AND TABLE_NAME IN ('regimental_activity_seller', 'regimental_seller_detail', 'regimental_goods_sku')
            """)
            for row in await cur.fetchall():
                print(f"{row['TABLE_NAME']}: {row['TABLE_ROWS']} rows, {row['data_mb']}MB data + {row['index_mb']}MB idx = {row['total_mb']}MB total")

            # Average row size
            await cur.execute("""
                SELECT 
                    TABLE_NAME,
                    ROUND(AVG_ROW_LENGTH, 0) AS avg_row_bytes
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = 'tzdb'
                AND TABLE_NAME IN ('regimental_activity_seller', 'regimental_seller_detail', 'regimental_goods_sku')
            """)
            for row in await cur.fetchall():
                print(f"{row['TABLE_NAME']}: avg row {row['avg_row_bytes']} bytes")

    pool.close()
    await pool.wait_closed()

asyncio.run(main())
