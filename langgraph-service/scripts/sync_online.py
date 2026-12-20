"""Sync online products to Milvus - threaded parallel embedding."""
from dotenv import load_dotenv
load_dotenv()
import os, sys, time, aiomysql, logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, unquote
from pymilvus import MilvusClient
from volcenginesdkarkruntime import Ark
WORKERS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
DRY = '--dry' in sys.argv
MILVUS_HOST = os.environ.get('MILVUS_HOST', '127.0.0.1')
MILVUS_PORT = int(os.environ.get('MILVUS_PORT', '19530'))
READONLY_DB_URL = os.environ.get('READONLY_DB_URL')
ARK_API_KEY = os.environ.get('ARK_API_KEY')
if not READONLY_DB_URL:
    print("FATAL: READONLY_DB_URL not set", file=sys.stderr); sys.exit(1)
if not ARK_API_KEY:
    print("FATAL: ARK_API_KEY not set", file=sys.stderr); sys.exit(1)
EMBED_MODEL = 'doubao-embedding-vision-251215'

def embed_sync(text):
    ark = Ark(base_url="https://ark.cn-beijing.volces.com/api/v3", api_key=ARK_API_KEY)
    resp = ark.multimodal_embeddings.create(model=EMBED_MODEL, input=[{"type": "text", "text": text}])
    return list(resp.data.embedding)

def embed_batch_threaded(texts, workers):
    results = [None] * len(texts)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(embed_sync, t): i for i, t in enumerate(texts)}
        done = 0
        for f in as_completed(futures):
            idx = futures[f]
            results[idx] = f.result()
            done += 1
            if done % 200 == 0: print(f"  embedded {done}/{len(texts)}", flush=True)
    return results

async def main():
    t0 = time.time()
    print(f"Workers: {WORKERS}")
    u = urlparse(READONLY_DB_URL)
    pool = await aiomysql.create_pool(host=u.hostname, port=u.port or 3306, user=unquote(u.username) or '', password=unquote(u.password) or '', db=u.path.lstrip('/'), minsize=1, maxsize=3, autocommit=True)
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute('SELECT id, product_name, category_name, shop_name, product_price, lowest_price, commission_rate, sales, dsr FROM regimental_activity_seller WHERE deleted=0 AND product_online=1')
            rows = await cur.fetchall()
    pool.close(); await pool.wait_closed()
    print(f'MySQL online: {len(rows)}')

    mc = MilvusClient(uri=f'http://{MILVUS_HOST}:{MILVUS_PORT}')
    # Use logical count for progress. row_count is physical and may include old versions.
    stats = mc.get_collection_stats('products')
    try:
        count_rows = mc.query(collection_name='products', filter='product_id != ""', output_fields=['count(*)'])
        milvus_count = int(count_rows[0].get('count(*)', 0)) if count_rows else 0
    except Exception:
        milvus_count = stats.get('row_count', 0)
    print(f'Milvus: {milvus_count} | Cloud online: {len(rows)}')
    # Rows synced in ASC id order; skip the synced portion + use Milvus PK to dedup overlap
    skip = max(0, milvus_count - 10000)  # conservative overlap to avoid gaps
    new_rows = rows[skip:]
    print(f'Skipped {skip}, remaining: {len(new_rows)}')
    print(f'To sync: {len(new_rows)}')
    if not new_rows: print('Nothing!'); return

    BATCH = 500; total = 0
    for bs in range(0, len(new_rows), BATCH):
        batch = new_rows[bs:bs+BATCH]
        texts = [' | '.join(str(r.get(k,'')) for k in ['product_name','category_name','shop_name'] if r.get(k)) or 'unknown' for r in batch]
        print(f'[{bs//BATCH+1}/{len(new_rows)//BATCH+1}] embedding {len(texts)}...')
        t_emb = time.time()
        vectors = embed_batch_threaded(texts, WORKERS)
        print(f'  embed done {time.time()-t_emb:.0f}s, inserting...')
        if DRY: total += len(batch); continue
        entities = []
        for i, r in enumerate(batch):
            cf = 0.0
            try: cf = abs(float(r.get('commission_rate','0') or '0')) / 10000
            except (ValueError, TypeError, AttributeError):
                logging.warning("commission_parse_skip product_id=%s raw=%s", r.get("id"), r.get("commission_rate"))
            entities.append({
                'product_id': str(r['id']),
                'product_id_num': int(r['id']),
                'product_name': str(r.get('product_name','')),
                'category': str(r.get('category_name','')),
                'sub_category': '',
                'brand': str(r.get('shop_name','')),
                'status': '上架',
                'list_price': float(r.get('product_price') or r.get('lowest_price') or 0) / 100,
                'commission_rate': cf,
                'sales_volume_30d': int(r.get('sales',0) or 0),
                'positive_rate': 0.0, 'supplier_region': '', 'shelf_time': 0,
                'description_vec': vectors[i],
                'description_text': texts[i],
            })
        mc.upsert(collection_name="products", data=entities)
        total += len(entities)
        elapsed = time.time() - t0
        rate = total / elapsed if elapsed > 0 else 0
        eta = (len(new_rows) - total) / rate if rate > 0 else 0
        print(f'  Total: {total} ({total*100/len(new_rows):.1f}%), rate: {rate:.0f}/s, ETA: {eta/60:.0f}min')
    print(f'Done! {total} in {time.time()-t0:.0f}s')

import asyncio
asyncio.run(main())
