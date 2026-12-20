from dotenv import load_dotenv
load_dotenv()
import os, asyncio, sys
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from urllib.parse import urlparse, unquote
import aiomysql

async def main():
    readonly_db_url = os.environ.get("READONLY_DB_URL")
    if not readonly_db_url:
        print("FATAL: READONLY_DB_URL not set", file=sys.stderr); sys.exit(1)
    url = urlparse(readonly_db_url)
    pool = await aiomysql.create_pool(
        host=url.hostname, port=url.port or 3306,
        user=unquote(url.username) if url.username else "",
        password=unquote(url.password) if url.password else "",
        db=url.path.lstrip("/"), charset="utf8mb4", minsize=1, maxsize=2,
    )
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("""SELECT COUNT(*) as cnt FROM regimental_activity_seller
                WHERE deleted=0 AND category_name LIKE %s""", ("%拖鞋%",))
            r = await cur.fetchone()
            print(f"Category LIKE '%拖鞋%': {r['cnt']} total")

            await cur.execute("""SELECT COUNT(*) as cnt FROM regimental_activity_seller
                WHERE deleted=0 AND category_name LIKE '%拖鞋%' AND product_online=1""")
            r = await cur.fetchone()
            print(f"  Online: {r['cnt']}")

            await cur.execute("""SELECT COUNT(*) as cnt FROM regimental_activity_seller
                WHERE deleted=0 AND (product_name LIKE %s OR sub_product_name LIKE %s)""",
                ("%拖鞋%", "%拖鞋%"))
            r = await cur.fetchone()
            print(f"Name LIKE '%拖鞋%': {r['cnt']} total")

            await cur.execute("""SELECT COUNT(*) as cnt FROM regimental_activity_seller
                WHERE deleted=0 AND (product_name LIKE %s OR sub_product_name LIKE %s) AND product_online=1""",
                ("%拖鞋%", "%拖鞋%"))
            r = await cur.fetchone()
            print(f"  Online: {r['cnt']}")

            await cur.execute("""SELECT id, product_name, category_name, product_price/100 as price, sales
                FROM regimental_activity_seller
                WHERE deleted=0 AND product_online=1 AND (product_name LIKE %s OR sub_product_name LIKE %s)
                ORDER BY sales DESC LIMIT 5""",
                ("%拖鞋%", "%拖鞋%"))
            rows = await cur.fetchall()
            print("\nSample online 拖鞋:")
            for r in rows:
                pname = (r["product_name"] or "")[:60]
                print(f"  [{r['id']}] {pname} | {r['category_name']} | ¥{r['price']} | sales:{r['sales']}")

    pool.close()
    await pool.wait_closed()

asyncio.run(main())
