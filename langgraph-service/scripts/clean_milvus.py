"""Clean Milvus rows that are not valid online products.

Usage:
  python clean_milvus.py          # dry-run
  python clean_milvus.py --do-it  # execute deletion
"""

from dotenv import load_dotenv
load_dotenv()

import os
import sys
import asyncio
import aiomysql
from urllib.parse import urlparse, unquote
from pymilvus import MilvusClient

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

MILVUS_HOST = os.environ.get("MILVUS_HOST", "127.0.0.1")
MILVUS_PORT = int(os.environ.get("MILVUS_PORT", "19530"))
READONLY_DB_URL = os.environ.get("READONLY_DB_URL")
if not READONLY_DB_URL:
    print("FATAL: READONLY_DB_URL not set", file=sys.stderr)
    sys.exit(1)

DRY_RUN = "--do-it" not in sys.argv


def scan_milvus_ids(mc, max_id: int) -> list[str]:
    fields = mc.describe_collection("products").get("fields", [])
    names = {f.get("name") or f.get("field_name") for f in fields}
    if "product_id_num" not in names:
        raise RuntimeError("Milvus collection lacks product_id_num; rebuild it before cleanup")

    ids: list[str] = []
    step = int(os.environ.get("MILVUS_SCAN_RANGE_SIZE", "10000"))
    query_limit = int(os.environ.get("MILVUS_SCAN_QUERY_LIMIT", "16384"))
    start = 0
    scan_max = max_id + 1000000
    while start <= scan_max:
        end = start + step
        rows = mc.query(
            collection_name="products",
            filter=f"product_id_num >= {start} and product_id_num < {end}",
            output_fields=["product_id", "product_id_num"],
            limit=query_limit,
        )
        if len(rows) >= query_limit:
            raise RuntimeError(f"Milvus scan range [{start}, {end}) reached query limit")
        ids.extend(str(r["product_id"]) for r in rows if r.get("product_id"))
        start = end
    return ids


async def main():
    u = urlparse(READONLY_DB_URL)
    pool = await aiomysql.create_pool(
        host=u.hostname,
        port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1,
        maxsize=2,
        autocommit=True,
    )
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT id FROM regimental_activity_seller WHERE deleted=0 AND product_online=1")
            rows = await cur.fetchall()
    pool.close()
    await pool.wait_closed()

    online_ids = {str(r["id"]) for r in rows}
    max_id = max((int(r["id"]) for r in rows), default=0)
    print(f"MySQL online: {len(online_ids)}")

    mc = MilvusClient(uri=f"http://{MILVUS_HOST}:{MILVUS_PORT}")
    stats = mc.get_collection_stats("products")
    print(f"Milvus before physical row_count: {stats.get('row_count', 0)}")

    if DRY_RUN:
        print("DRY-RUN only. Pass --do-it to delete stale Milvus rows.")

    total_stale = 0
    total_keep = 0
    all_ids = scan_milvus_ids(mc, max_id)
    for i in range(0, len(all_ids), 8000):
        batch_ids = all_ids[i:i + 8000]
        stale = [pid for pid in batch_ids if pid not in online_ids]
        total_keep += len(batch_ids) - len(stale)
        if stale and not DRY_RUN:
            id_filter = ",".join(f'"{pid}"' for pid in stale)
            mc.delete(collection_name="products", filter=f"product_id in [{id_filter}]")
        total_stale += len(stale)
        if (i // 8000) % 5 == 0:
            print(f"  Round {i // 8000 + 1}: {total_stale} stale, {total_keep} keep")

    if DRY_RUN:
        print(f"[DRY-RUN] Would delete {total_stale}; keep {total_keep}. Pass --do-it to execute.")
    else:
        print(f"Done! Deleted {total_stale}; kept {total_keep}.")


if __name__ == "__main__":
    asyncio.run(main())
