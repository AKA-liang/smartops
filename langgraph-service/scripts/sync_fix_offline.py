"""Fix Milvus status for products that are offline in cloud."""
import os, sys, asyncio, aiomysql
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
from pymilvus import MilvusClient
from urllib.parse import urlparse, unquote

async def main():
    readonly_db_url = os.environ.get("READONLY_DB_URL")
    if not readonly_db_url:
        print("FATAL: READONLY_DB_URL not set in environment or .env file", file=sys.stderr)
        sys.exit(1)
    u = urlparse(readonly_db_url)
    pool = await aiomysql.create_pool(
        host=u.hostname, port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1, maxsize=5, autocommit=True, connect_timeout=15,
    )

    mc = MilvusClient(uri=f"http://{os.environ.get('MILVUS_HOST','127.0.0.1')}:{os.environ.get('MILVUS_PORT','19530')}")

    # Get all offline IDs from cloud
    offline_ids = set()
    offset = 0
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            while True:
                await cur.execute(
                    "SELECT id FROM regimental_activity_seller "
                    "WHERE deleted=0 AND product_online=0 ORDER BY id LIMIT 50000 OFFSET %s",
                    (offset,)
                )
                batch = await cur.fetchall()
                if not batch: break
                for r in batch: offline_ids.add(str(r[0]))
                offset += len(batch)
    print(f"Cloud offline: {len(offline_ids)}")

    # Find mismatches by direct PK lookup. Avoid VARCHAR PK full scans.
    to_fix = []
    offline_list = list(offline_ids)
    for i in range(0, len(offline_list), 1000):
        results = mc.get(
            collection_name="products",
            ids=offline_list[i:i+1000],
            output_fields=["product_id", "status"],
        )
        for r in results:
            if str(r["product_id"]) in offline_ids and r.get("status") == "上架":
                to_fix.append(str(r["product_id"]))

    print(f"To fix: {len(to_fix)}")
    if not to_fix:
        print("Nothing to fix!"); pool.close(); await pool.wait_closed(); return

    ALL_FIELDS = ["product_id", "product_id_num", "product_name", "category", "sub_category", "brand",
                  "status", "list_price", "commission_rate", "sales_volume_30d",
                  "positive_rate", "supplier_region", "shelf_time", "description_text",
                  "description_vec"]

    BATCH = 100
    fixed = 0
    for i in range(0, len(to_fix), BATCH):
        batch_ids = to_fix[i:i+BATCH]
        entities = mc.get(collection_name="products", ids=batch_ids, output_fields=ALL_FIELDS)
        for e in entities:
            e["product_id_num"] = int(e["product_id"])
            e["status"] = "下架"
        mc.upsert(collection_name="products", data=entities)
        fixed += len(entities)
        print(f"  Fixed: {fixed}/{len(to_fix)}")

    print(f"Done! Fixed {fixed} products")
    pool.close(); await pool.wait_closed()

asyncio.run(main())
