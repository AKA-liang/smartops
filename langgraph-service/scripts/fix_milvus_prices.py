"""Dry-run: find Milvus products with list_price=0 that have valid prices in cloud DB.
Run with --fix to actually upsert corrected prices.
Usage: python scripts/fix_milvus_prices.py [--fix]
"""

import os, sys, asyncio, argparse
from pymilvus import MilvusClient
import aiomysql
from urllib.parse import urlparse, unquote
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))

MILVUS_HOST = os.environ.get("MILVUS_HOST", "127.0.0.1")
MILVUS_PORT = int(os.environ.get("MILVUS_PORT", "19530"))
READONLY_DB_URL = os.environ.get("READONLY_DB_URL")


async def main(fix: bool):
    if not READONLY_DB_URL:
        print("FATAL: READONLY_DB_URL not set")
        sys.exit(1)

    mc = MilvusClient(uri=f"http://{MILVUS_HOST}:{MILVUS_PORT}")
    mc.load_collection("products")
    u = urlparse(READONLY_DB_URL)
    db = await aiomysql.create_pool(
        host=u.hostname, port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1, maxsize=5, autocommit=True,
    )

    # Find products in Milvus with list_price == 0 and status = 上架
    candidates = []

    iterator = mc.query_iterator(
            collection_name="products",
        batch_size=5000,
        filter="list_price == 0",
            output_fields=["product_id", "product_name", "list_price"],
        )
    try:
        while True:
            results = iterator.next()
            if not results:
                break
            candidates.extend(str(r["product_id"]) for r in results if r.get("product_id"))
    finally:
        iterator.close()

    print(f"Milvus list_price=0: {len(candidates)} products")

    if not candidates:
        print("Nothing to fix.")
        db.close()
        await db.wait_closed()
        return

    # Check cloud DB for valid prices
    fixable = []
    async with db.acquire() as conn:
        async with conn.cursor() as cur:
            for i in range(0, len(candidates), 500):
                batch = candidates[i:i+500]
                placeholders = ",".join(["%s"] * len(batch))
                await cur.execute(
                    f"SELECT id, product_price, lowest_price FROM regimental_activity_seller "
                    f"WHERE deleted=0 AND product_online=1 AND id IN ({placeholders})",
                    batch,
                )
                for row in await cur.fetchall():
                    pp = int(row[1] or 0)
                    lp = int(row[2] or 0)
                    price = pp or lp
                    if price > 0:
                        fixable.append((row[0], price / 100))

    print(f"Fixable (valid price in cloud): {len(fixable)}")

    if not fix:
        print("Dry-run complete. Run with --fix to upsert corrected prices.")
        db.close()
        await db.wait_closed()
        return

    print("Upserting corrected prices...")
    ALL_FIELDS = [
        "product_id", "product_id_num", "product_name", "category", "sub_category", "brand",
        "status", "list_price", "commission_rate", "sales_volume_30d",
        "positive_rate", "supplier_region", "shelf_time", "description_text",
        "description_vec",
    ]
    corrected = 0
    for i in range(0, len(fixable), 100):
        batch = fixable[i:i+100]
        price_map = {str(pid): price for pid, price in batch}
        try:
            entities = mc.get(collection_name="products", ids=list(price_map), output_fields=ALL_FIELDS)
            for e in entities:
                e["product_id_num"] = int(e["product_id"])
                e["list_price"] = price_map.get(e["product_id"], e["list_price"])
            mc.upsert(collection_name="products", data=entities)
            corrected += len(entities)
        except Exception as e:
            print(f"  Batch failed at offset {i}: {e}")
    print(f"Corrected: {corrected}")

    db.close()
    await db.wait_closed()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fix", action="store_true", help="Actually upsert corrected prices (default: dry-run only)")
    args = parser.parse_args()
    asyncio.run(main(args.fix))
