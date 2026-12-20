from dotenv import load_dotenv
load_dotenv()
import os, asyncio, sys
if sys.platform == 'win32':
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
        db=url.path.lstrip("/"), charset='utf8mb4', minsize=1, maxsize=2,
    )
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute('SELECT id, product_name FROM regimental_activity_seller WHERE deleted=0 AND product_online=1')
            rows = await cur.fetchall()
    pool.close()
    await pool.wait_closed()

    total = len(rows)
    ids = [str(r['id']) for r in rows]
    print(f'MySQL online: {total}')

    from pymilvus import MilvusClient
    mc = MilvusClient(uri=f'http://{os.environ.get("MILVUS_HOST","127.0.0.1")}:{os.environ.get("MILVUS_PORT","19530")}')

    in_milvus = 0
    batch_size = 10000
    for i in range(0, total, batch_size):
        batch = ids[i:i+batch_size]
        id_filter = ','.join(f'"{pid}"' for pid in batch)
        results = mc.query(
            collection_name='products',
            filter=f'product_id in [{id_filter}]',
            output_fields=['product_id'],
            limit=batch_size,
        )
        in_milvus += len(results)
        if (i // batch_size) % 10 == 0:
            print(f'  Checked {i}/{total} ...')

    missing = total - in_milvus
    print(f'Online AND in Milvus: {in_milvus}')
    print(f'Online NOT in Milvus (need sync): {missing}')
    print(f'Coverage: {in_milvus*100/total:.1f}%')

asyncio.run(main())
