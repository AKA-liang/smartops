"""Rebuild the legacy Milvus products collection safely from local seller_snapshot.

The script builds a clean target collection with product_id_num, reusing vectors
from the current source collection when possible. Missing vectors are embedded.

Usage:
  python -u rebuild_milvus.py --target products_legacy_rebuild
  python -u rebuild_milvus.py --target products_legacy_rebuild --switch
"""

import argparse
import asyncio
import hashlib
import json
import os
import time
from datetime import datetime
from urllib.parse import urlparse, unquote

import aiomysql
from dotenv import load_dotenv
from pymilvus import DataType, MilvusClient
from volcenginesdkarkruntime import Ark

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

MILVUS_HOST = os.environ.get("MILVUS_HOST", "127.0.0.1")
MILVUS_PORT = int(os.environ.get("MILVUS_PORT", "19530"))
SOURCE_COLLECTION = os.environ.get("MILVUS_SOURCE_COLLECTION", "products")
LOCAL_PRODUCT_DB_URL = (
    os.environ.get("LOCAL_PRODUCT_WRITE_DB_URL")
    or os.environ.get("LOCAL_PRODUCT_DB_URL")
    or ""
)
ARK_API_KEY = os.environ.get("ARK_API_KEY")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "doubao-embedding-vision-251215")
VECTOR_DIM = int(os.environ.get("MILVUS_VECTOR_DIM", "2048"))

SCALAR_FIELDS = [
    "product_id",
    "product_id_num",
    "product_name",
    "category",
    "sub_category",
    "brand",
    "status",
    "list_price",
    "commission_rate",
    "sales_volume_30d",
    "positive_rate",
    "supplier_region",
    "shelf_time",
    "description_text",
]
ALL_FIELDS = SCALAR_FIELDS + ["description_vec"]
OLD_OUTPUT_FIELDS = [f for f in ALL_FIELDS if f != "product_id_num"]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default="products_legacy_rebuild")
    parser.add_argument("--source", default=SOURCE_COLLECTION)
    parser.add_argument("--batch-size", type=int, default=int(os.environ.get("REBUILD_BATCH_SIZE", "500")))
    parser.add_argument(
        "--start-after-id",
        type=int,
        default=int(os.environ.get("REBUILD_START_AFTER_ID", "0")),
        help="Resume from local seller_snapshot id greater than this value.",
    )
    parser.add_argument(
        "--check-existing-target",
        action="store_true",
        help="Check and skip ids already present in target; this loads the target collection and is memory-expensive.",
    )
    parser.add_argument(
        "--progress-count-interval",
        type=int,
        default=int(os.environ.get("REBUILD_PROGRESS_COUNT_INTERVAL", "20")),
        help="Run target count(*) every N batches while rebuilding; final count is always exact.",
    )
    parser.add_argument("--force-drop-target", action="store_true")
    parser.add_argument("--switch", action="store_true")
    parser.add_argument("--min-coverage", type=float, default=float(os.environ.get("REBUILD_MIN_COVERAGE", "0.995")))
    return parser.parse_args()


def collection_field_names(client: MilvusClient, collection: str) -> set[str]:
    desc = client.describe_collection(collection)
    return {f.get("name") for f in desc.get("fields", [])}


def create_schema(client: MilvusClient, collection: str, force_drop: bool):
    if client.has_collection(collection):
        if not force_drop:
            field_names = collection_field_names(client, collection)
            if "product_id_num" not in field_names:
                raise RuntimeError(
                    f"target collection {collection!r} already exists but lacks product_id_num; "
                    "choose a new target or pass --force-drop-target"
                )
            return
        client.drop_collection(collection)

    schema = client.create_schema(enable_dynamic_field=True)
    schema.add_field(field_name="product_id", datatype=DataType.VARCHAR, max_length=64, is_primary=True)
    schema.add_field(field_name="product_id_num", datatype=DataType.INT64)
    schema.add_field(field_name="product_name", datatype=DataType.VARCHAR, max_length=512)
    schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=128)
    schema.add_field(field_name="sub_category", datatype=DataType.VARCHAR, max_length=128)
    schema.add_field(field_name="brand", datatype=DataType.VARCHAR, max_length=256)
    schema.add_field(field_name="status", datatype=DataType.VARCHAR, max_length=32)
    schema.add_field(field_name="list_price", datatype=DataType.DOUBLE)
    schema.add_field(field_name="commission_rate", datatype=DataType.DOUBLE)
    schema.add_field(field_name="sales_volume_30d", datatype=DataType.INT64)
    schema.add_field(field_name="positive_rate", datatype=DataType.DOUBLE)
    schema.add_field(field_name="supplier_region", datatype=DataType.VARCHAR, max_length=64)
    schema.add_field(field_name="shelf_time", datatype=DataType.INT64)
    schema.add_field(field_name="description_vec", datatype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM)
    schema.add_field(field_name="description_text", datatype=DataType.VARCHAR, max_length=4096)

    client.create_collection(collection_name=collection, schema=schema)
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="description_vec",
        index_type="IVF_FLAT",
        metric_type="COSINE",
        params={"nlist": 1024},
    )
    index_params.add_index(
        field_name="product_id_num",
        index_type="STL_SORT",
    )
    client.create_index(collection, index_params)


def build_description(row: dict) -> str:
    parts = [str(row.get(k, "") or "") for k in ("product_name", "category_name", "shop_name")]
    text = " | ".join(p for p in parts if p and p != "None")
    return text if text.strip() else "unknown"


def parse_commission(raw) -> float:
    try:
        return abs(float(str(raw or "0"))) / 10000
    except (ValueError, TypeError):
        return 0.0


def parse_dsr(raw) -> float:
    try:
        value = float(str(raw or "0"))
        return value if value > 5 else value * 20
    except (ValueError, TypeError):
        return 0.0


def logical_count(client: MilvusClient, collection: str) -> int:
    rows = with_loaded_collection(
        client,
        collection,
        lambda: client.query(
            collection_name=collection,
            filter='product_id != ""',
            output_fields=["count(*)"],
        ),
    )
    return int(rows[0].get("count(*)", 0)) if rows else 0


def _is_collection_not_loaded(exc: Exception) -> bool:
    return "collection not loaded" in str(exc).lower()


def with_loaded_collection(client: MilvusClient, collection: str, fn, attempts: int = 3):
    last_error = None
    for _ in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last_error = exc
            if not _is_collection_not_loaded(exc):
                raise
            client.load_collection(collection)
            time.sleep(1)
    raise last_error


async def local_pool():
    if not LOCAL_PRODUCT_DB_URL:
        raise RuntimeError("LOCAL_PRODUCT_DB_URL or LOCAL_PRODUCT_WRITE_DB_URL is required")
    u = urlparse(LOCAL_PRODUCT_DB_URL)
    return await aiomysql.create_pool(
        host=u.hostname,
        port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1,
        maxsize=3,
        autocommit=True,
        connect_timeout=10,
        pool_recycle=3600,
    )


async def fetch_batch(pool, last_id: int, limit: int) -> list[dict]:
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, product_name, category_name, product_price, lowest_price, "
                "commission_rate, sales, dsr, product_online, shop_name "
                "FROM seller_snapshot "
                "WHERE deleted=0 AND product_online=1 AND id > %s "
                "ORDER BY id LIMIT %s",
                (last_id, limit),
            )
            return await cur.fetchall()


async def local_online_count(pool) -> int:
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot WHERE deleted=0 AND product_online=1")
            row = await cur.fetchone()
            return int(row["cnt"] or 0)


def embed_texts(ark: Ark, texts: list[str]) -> list[list[float]]:
    vectors = []
    for text in texts:
        resp = ark.multimodal_embeddings.create(
            model=EMBED_MODEL,
            input=[{"type": "text", "text": text}],
        )
        vectors.append(list(resp.data.embedding))
    return vectors


def entity_from_row(row: dict, vector: list[float], description: str) -> dict:
    pid = int(row["id"])
    return {
        "product_id": str(pid),
        "product_id_num": pid,
        "product_name": str(row.get("product_name", "") or ""),
        "category": str(row.get("category_name", "") or ""),
        "sub_category": "",
        "brand": str(row.get("shop_name", "") or ""),
        "status": "上架",
        "list_price": float(row.get("product_price") or row.get("lowest_price") or 0) / 100,
        "commission_rate": parse_commission(row.get("commission_rate", "0")),
        "sales_volume_30d": int(row.get("sales", 0) or 0),
        "positive_rate": parse_dsr(row.get("dsr", "0")),
        "supplier_region": "",
        "shelf_time": 0,
        "description_text": description,
        "description_vec": vector,
        "update_time": int(time.time()),
    }


async def rebuild(args):
    active = os.environ.get("MILVUS_PRODUCTS_COLLECTION", "products_v2")
    if args.target in {args.source, active}:
        raise ValueError("Use a separate, inactive target for the legacy schema")
    if args.switch and args.source == active:
        raise ValueError("Cannot replace the active sync collection with the legacy schema")
    client = MilvusClient(uri=f"http://{MILVUS_HOST}:{MILVUS_PORT}")
    ark = None
    create_schema(client, args.target, args.force_drop_target)
    source_exists = client.has_collection(args.source)
    if source_exists:
        client.load_collection(args.source)

    pool = await local_pool()
    try:
        total = await local_online_count(pool)
        done = None
        if args.check_existing_target:
            done = logical_count(client, args.target)
        print(json.dumps({
            "event": "rebuild_start",
            "source": args.source,
            "target": args.target,
            "local_online": total,
            "target_existing": done,
            "start_after_id": args.start_after_id,
        }, ensure_ascii=False), flush=True)

        last_id = args.start_after_id
        reused = embedded = skipped = upserted = 0
        batch_index = 0
        current = done
        while True:
            rows = await fetch_batch(pool, last_id, args.batch_size)
            if not rows:
                break
            batch_index += 1
            ids = [str(int(r["id"])) for r in rows]
            existing_target = set()
            if args.check_existing_target:
                existing_target = {
                    str(r["product_id"])
                    for r in with_loaded_collection(
                        client,
                        args.target,
                        lambda: client.get(collection_name=args.target, ids=ids, output_fields=["product_id"]),
                    )
                }
            work_rows = [r for r in rows if str(int(r["id"])) not in existing_target]
            skipped += len(rows) - len(work_rows)
            if work_rows:
                work_ids = [str(int(r["id"])) for r in work_rows]
                old_map = {}
                if source_exists:
                    old_entities = with_loaded_collection(
                        client,
                        args.source,
                        lambda: client.get(collection_name=args.source, ids=work_ids, output_fields=OLD_OUTPUT_FIELDS),
                    )
                    old_map = {str(e["product_id"]): e for e in old_entities if e.get("description_vec")}

                descriptions = {str(int(r["id"])): build_description(r) for r in work_rows}
                missing_rows = [r for r in work_rows if str(int(r["id"])) not in old_map]
                missing_vectors = {}
                if missing_rows:
                    if not ARK_API_KEY:
                        raise RuntimeError(
                            "ARK_API_KEY is required because some online products have no reusable source vector"
                        )
                    if ark is None:
                        ark = Ark(base_url="https://ark.cn-beijing.volces.com/api/v3", api_key=ARK_API_KEY)
                    vectors = embed_texts(ark, [descriptions[str(int(r["id"]))] for r in missing_rows])
                    missing_vectors = {str(int(r["id"])): v for r, v in zip(missing_rows, vectors)}
                    embedded += len(missing_rows)

                entities = []
                for row in work_rows:
                    pid = str(int(row["id"]))
                    vector = old_map.get(pid, {}).get("description_vec") or missing_vectors.get(pid)
                    if not vector:
                        continue
                    if pid in old_map:
                        reused += 1
                    entities.append(entity_from_row(row, vector, descriptions[pid]))
                if entities:
                    client.upsert(collection_name=args.target, data=entities)
                    upserted += len(entities)

            last_id = int(rows[-1]["id"])
            if args.progress_count_interval > 0 and batch_index % args.progress_count_interval == 0:
                if args.check_existing_target:
                    current = logical_count(client, args.target)
            print(json.dumps({
                "event": "rebuild_progress",
                "last_id": last_id,
                "target_count": current,
                "local_online": total,
                "reused_vectors": reused,
                "embedded_vectors": embedded,
                "skipped_existing": skipped,
                "upserted": upserted,
            }, ensure_ascii=False), flush=True)

        client.flush(collection_name=args.target)
        if source_exists:
            client.release_collection(args.source)
            time.sleep(2)
        client.load_collection(args.target)
        final_count = logical_count(client, args.target)
        coverage = final_count / total if total else 0
        print(json.dumps({"event": "rebuild_done", "target_count": final_count, "local_online": total, "coverage": coverage}, ensure_ascii=False), flush=True)
    finally:
        pool.close()
        await pool.wait_closed()
    if coverage < args.min_coverage:
        client.release_collection(args.target)
        if source_exists:
            client.load_collection(args.source)
        raise RuntimeError(f"coverage {coverage:.4f} below required {args.min_coverage:.4f}")

    if args.switch:
        backup = f"{args.source}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        if client.has_collection(args.source):
            client.rename_collection(args.source, backup)
        client.release_collection(args.target)
        client.rename_collection(args.target, args.source)
        client.load_collection(args.source)
        print(json.dumps({"event": "switch_done", "active": args.source, "backup": backup}, ensure_ascii=False), flush=True)
    else:
        client.release_collection(args.target)
        if source_exists:
            client.load_collection(args.source)


if __name__ == "__main__":
    asyncio.run(rebuild(parse_args()))
