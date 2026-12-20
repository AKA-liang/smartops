"""同步真实商品数据到 Milvus (限测试量)"""
from dotenv import load_dotenv
load_dotenv()

import os
import asyncio
import sys
from volcenginesdkarkruntime import Ark
from pymilvus import MilvusClient

MILVUS_HOST = os.environ.get("MILVUS_HOST", "127.0.0.1")
MILVUS_PORT = int(os.environ.get("MILVUS_PORT", "19530"))
READONLY_DB_URL = os.environ.get("READONLY_DB_URL")
ARK_API_KEY = os.environ.get("ARK_API_KEY")
if not READONLY_DB_URL:
    print("FATAL: READONLY_DB_URL not set", file=sys.stderr); sys.exit(1)
if not ARK_API_KEY:
    print("FATAL: ARK_API_KEY not set", file=sys.stderr); sys.exit(1)
EMBED_MODEL = "doubao-embedding-vision-251215"

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 1000

ark = Ark(base_url="https://ark.cn-beijing.volces.com/api/v3", api_key=ARK_API_KEY)


async def embed_batch(texts: list[str]) -> list[list[float]]:
    loop = asyncio.get_running_loop()
    vectors = []
    for i, text in enumerate(texts):
        if i % 10 == 0:
            print(f"  embedding {i+1}/{len(texts)}...", flush=True)
        resp = await loop.run_in_executor(
            None,
            lambda t=text: ark.multimodal_embeddings.create(
                model=EMBED_MODEL,
                input=[{"type": "text", "text": t}],
            ),
        )
        vectors.append(list(resp.data.embedding))
    return vectors


async def main():
    import aiomysql
    from urllib.parse import urlparse, unquote
    u = urlparse(READONLY_DB_URL)
    pool = await aiomysql.create_pool(
        host=u.hostname,
        port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1, maxsize=3,
        autocommit=True,
        connect_timeout=10,
    )

    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, product_name, category_name, shop_name, product_online, "
                "product_price, lowest_price, commission_rate, cos_fee, sales, dsr, shop_phone, "
                "create_time, update_time "
                "FROM regimental_activity_seller WHERE deleted = 0 LIMIT %s",
                (LIMIT,),
            )
            rows = await cur.fetchall()
    pool.close()
    await pool.wait_closed()

    print(f"Got {len(rows)} products from real DB")

    texts = []
    for r in rows:
        parts = [
            str(r.get("product_name", "")),
            str(r.get("category_name", "")),
            str(r.get("shop_name", "")),
        ]
        texts.append(" | ".join(p for p in parts if p and p != "None"))

    print(f"Generating embeddings...")
    all_vectors = await embed_batch(texts)
    print(f"Embedded {len(all_vectors)} items, dim={len(all_vectors[0])}")

    entities = []
    for i, r in enumerate(rows):
        commission_float = 0.0
        try:
            commission_float = abs(float(r.get("commission_rate", "0") or "0")) / 10000
        except (ValueError, TypeError):
            pass

        dsr_val = 0.0
        try:
            raw = float(r.get("dsr", "0") or "0")
            dsr_val = raw if raw > 5 else raw * 20  # 百分制 vs 5分制
        except (ValueError, TypeError):
            pass

        entities.append({
            "product_id": str(r["id"]),
            "product_id_num": int(r["id"]),
            "product_name": str(r.get("product_name", "")),
            "category": str(r.get("category_name", "")),
            "sub_category": "",
            "brand": str(r.get("shop_name", "")),
            "status": "上架" if r.get("product_online") == 1 else "下架",
            "list_price": float(r.get("product_price") or r.get("lowest_price") or 0) / 100,
            "commission_rate": commission_float,
            "sales_volume_30d": int(r.get("sales", 0) or 0),
            "positive_rate": dsr_val,
            "supplier_region": "",
            "shelf_time": 0,
            "description_vec": all_vectors[i],
            "description_text": texts[i],
        })

    milvus = MilvusClient(uri=f"http://{MILVUS_HOST}:{MILVUS_PORT}")
    milvus.delete(collection_name="products", filter="product_id != ''")
    milvus.upsert(collection_name="products", data=entities)
    print(f"Inserted {len(entities)} entities into Milvus")


if __name__ == "__main__":
    asyncio.run(main())
