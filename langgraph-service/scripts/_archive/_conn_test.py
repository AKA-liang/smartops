import aiomysql, asyncio, os
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

async def main():
    try:
        u = os.environ.get("READONLY_DB_URL", "")
        if not u:
            raise SystemExit("FATAL: READONLY_DB_URL not set")
        from urllib.parse import urlparse, unquote
        p = urlparse(u)
        pool = await aiomysql.create_pool(
            host=p.hostname, port=p.port or 3306,
            user=unquote(p.username) if p.username else "",
            password=unquote(p.password) if p.password else "",
            db=p.path.lstrip("/"),
            charset="utf8mb4",
            minsize=1, maxsize=2,
            connect_timeout=10,
        )
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("SELECT 1 AS test")
                r = await cur.fetchone()
                print(f"Connected OK: {r}")

                # Check seller table
                await cur.execute(
                    "SELECT COUNT(*) AS total, "
                    "SUM(deleted=0 AND product_online=1) AS online, "
                    "SUM(deleted=0 AND product_online=0) AS offline, "
                    "SUM(deleted=1) AS deleted "
                    "FROM regimental_activity_seller"
                )
                stats = await cur.fetchone()
                print(f"\nseller table: {stats}")

                # Recent updates
                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM regimental_activity_seller "
                    "WHERE update_time >= DATE_SUB(NOW(), INTERVAL 1 HOUR)"
                )
                r = await cur.fetchone()
                print(f"Updated last 1h: {r['cnt']}")

                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM regimental_activity_seller "
                    "WHERE update_time >= DATE_SUB(NOW(), INTERVAL 24 HOUR)"
                )
                r = await cur.fetchone()
                print(f"Updated last 24h: {r['cnt']}")

                # Latest update_time
                await cur.execute(
                    "SELECT MAX(update_time) AS latest FROM regimental_activity_seller"
                )
                r = await cur.fetchone()
                print(f"Latest update_time: {r['latest']}")

        pool.close()
        await pool.wait_closed()
    except Exception as e:
        print(f"ERROR: {e}")

asyncio.run(main())
