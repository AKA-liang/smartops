import aiomysql, asyncio, json, os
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
            await cur.execute("SELECT MAX(update_time) AS ts FROM regimental_activity_seller")
            r = await cur.fetchone()
            ts = str(r["ts"])
    pool.close(); await pool.wait_closed()
    import redis
    rds = redis.Redis(host="127.0.0.1", port=6379, decode_responses=True)
    cursor = {"ts": ts, "id": "0"}
    rds.set("sync:incremental:cursor", json.dumps(cursor))
    print(f"Cursor reset to: {ts}")
asyncio.run(main())
