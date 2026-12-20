r"""One-time cleanup: remove stale Milvus entries not in cloud RDS.
Usage: .venv\Scripts\python.exe scripts/sync_cleanup.py [--dry-run]
"""
import os, sys, asyncio, aiomysql
from dotenv import load_dotenv
load_dotenv()
from pymilvus import MilvusClient
from urllib.parse import urlparse, unquote

DRY = "--dry-run" in sys.argv

def scan_milvus_ids(mc, max_id: int) -> list[str]:
    fields = mc.describe_collection("products").get("fields", [])
    names = {f.get("name") or f.get("field_name") for f in fields}
    if "product_id_num" not in names:
        raise RuntimeError("Milvus collection lacks product_id_num; rebuild it before cleanup")
    ids = []
    step = int(os.environ.get("MILVUS_SCAN_RANGE_SIZE", "10000"))
    query_limit = int(os.environ.get("MILVUS_SCAN_QUERY_LIMIT", "16384"))
    start = 0
    scan_max = max_id + 1000000
    while start <= scan_max:
        end = start + step
        results = mc.query(
            collection_name="products",
            filter=f"product_id_num >= {start} and product_id_num < {end}",
            output_fields=["product_id", "product_id_num"],
            limit=query_limit,
        )
        if len(results) >= query_limit:
            raise RuntimeError(f"Milvus scan range [{start}, {end}) reached query limit")
        ids.extend(str(r["product_id"]) for r in results if r.get("product_id"))
        start = end
    return ids

async def main():
    readonly_db_url = os.environ.get("READONLY_DB_URL")
    if not readonly_db_url:
        print("FATAL: READONLY_DB_URL not set", file=sys.stderr); sys.exit(1)
    u = urlparse(readonly_db_url)
    pool = await aiomysql.create_pool(
        host=u.hostname, port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1, maxsize=3, autocommit=True, connect_timeout=15,
    )

    mc = MilvusClient(uri=f"http://{os.environ.get('MILVUS_HOST','127.0.0.1')}:{os.environ.get('MILVUS_PORT','19530')}")

    stats = mc.get_collection_stats("products")
    print(f"Milvus total: {stats}")

    # Collect all cloud IDs (only deleted=0, not checking product_online)
    cloud_ids = set()
    max_cloud_id = 0
    offset = 0
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            while True:
                await cur.execute(
                    "SELECT id FROM regimental_activity_seller WHERE deleted=0 ORDER BY id LIMIT 20000 OFFSET %s",
                    (offset,),
                )
                batch = await cur.fetchall()
                if not batch: break
                for r in batch:
                    cloud_ids.add(str(r[0]))
                    max_cloud_id = max(max_cloud_id, int(r[0]))
                offset += len(batch)
                if offset % 100000 == 0:
                    print(f"  Cloud scanned: {offset}...")

    print(f"Cloud IDs (deleted=0): {len(cloud_ids)}")

    # Scan Milvus and find stale entries
    stale = []
    milvus_ids = scan_milvus_ids(mc, max_cloud_id)
    for scanned, pid in enumerate(milvus_ids, start=1):
        if pid not in cloud_ids:
            stale.append(pid)
        if scanned % 100000 == 0:
            print(f"  Milvus scanned: {scanned}, stale: {len(stale)}...")

    print(f"\nStale entries (not in cloud): {len(stale)}")

    if stale and not DRY:
        BATCH = 1000
        for i in range(0, len(stale), BATCH):
            batch = stale[i:i+BATCH]
            id_filter = ",".join(f'"{pid}"' for pid in batch)
            mc.delete(collection_name="products", filter=f"product_id in [{id_filter}]")
            print(f"  Deleted: {i+len(batch)}/{len(stale)}")
        print(f"\nCleanup complete: {len(stale)} entries removed")
    elif stale:
        print(f"\n[DRY-RUN] Would delete {len(stale)} entries")
    else:
        print("\nNo stale entries found!")

    pool.close(); await pool.wait_closed()

asyncio.run(main())
