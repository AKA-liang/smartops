import aiomysql, asyncio, os
async def main():
    pool = await aiomysql.create_pool(
        host="127.0.0.1", port=3307,
        user=os.environ.get("LOCAL_CACHE_DB_USER", "root"),
        password=os.environ.get("LOCAL_CACHE_DB_PASS", "root_pass"),
        db="ecommerce", minsize=1, maxsize=1, autocommit=True)
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT COUNT(*) AS cnt FROM product_cache")
            row = await cur.fetchone()
            print(f"Cached products: {row['cnt']}")
    pool.close(); await pool.wait_closed()
asyncio.run(main())
