"""Normalize Milvus product status for the soft-delete policy.

Dry-run by default. Pass --apply to update Milvus statuses:
  online/上架 -> 上架
  offline/已下架/下架 -> 下架
  deleted or missing cloud rows -> 删除
"""

import argparse
import asyncio
import os
import time
from collections import Counter
from urllib.parse import unquote, urlparse

import aiomysql
from dotenv import load_dotenv
from pymilvus import MilvusClient


load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

STATUS_ONLINE = "上架"
STATUS_OFFLINE = "下架"
STATUS_DELETED = "删除"
LEGACY_ONLINE = {"online", STATUS_ONLINE}
LEGACY_OFFLINE = {"offline", "已下架", STATUS_OFFLINE}
ALL_SCALAR_FIELDS = [
    "product_id", "product_id_num", "product_name", "category", "sub_category", "brand",
    "status", "list_price", "commission_rate", "sales_volume_30d",
    "positive_rate", "supplier_region", "shelf_time", "description_text",
]
ALL_FIELDS = ALL_SCALAR_FIELDS + ["description_vec"]


def target_status(row):
    if row is None:
        return STATUS_DELETED
    if int(row.get("deleted") or 0) == 1:
        return STATUS_DELETED
    if int(row.get("product_online") or 0) == 1:
        return STATUS_ONLINE
    return STATUS_OFFLINE


async def create_pool(url: str):
    u = urlparse(url)
    return await aiomysql.create_pool(
        host=u.hostname,
        port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        minsize=1,
        maxsize=3,
        autocommit=True,
        connect_timeout=15,
        pool_recycle=3600,
    )


async def fetch_cloud_status(pool, ids):
    if not ids:
        return {}
    placeholders = ",".join(["%s"] * len(ids))
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, deleted, product_online FROM regimental_activity_seller "
                f"WHERE id IN ({placeholders})",
                list(ids),
            )
            rows = await cur.fetchall()
    return {int(row["id"]): row for row in rows}


async def max_cloud_id(pool):
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT COALESCE(MAX(id), 0) FROM regimental_activity_seller")
            row = await cur.fetchone()
    return int(row[0] or 0)


def scan_milvus(mc, max_id: int, step: int, limit: int):
    ranges = [(start, min(start + step, max_id + step)) for start in range(0, max_id + step + 1, step)]
    while ranges:
        start, end = ranges.pop(0)
        filter_expr = f"product_id_num >= {start} and product_id_num < {end}"
        count_rows = mc.query(
            collection_name="products",
            filter=filter_expr,
            output_fields=["count(*)"],
        )
        range_count = int((count_rows[0] or {}).get("count(*)", 0)) if count_rows else 0
        if range_count >= limit:
            if end - start <= 1:
                raise RuntimeError(f"Milvus scan range [{start}, {end}) still reached query limit")
            mid = start + ((end - start) // 2)
            ranges.insert(0, (mid, end))
            ranges.insert(0, (start, mid))
            continue
        rows = None
        last_error = None
        for _ in range(2):
            try:
                rows = mc.query(
                    collection_name="products",
                    filter=filter_expr,
                    output_fields=["product_id", "product_id_num", "status"],
                    limit=limit,
                )
                break
            except Exception as e:
                last_error = e
                mc.load_collection("products")
        if rows is None:
            raise last_error
        for row in rows:
            if row.get("product_id_num") is not None:
                yield row


def normalize_legacy_statuses(mc, apply: bool, limit: int):
    changes = Counter()
    for legacy, desired in (("online", STATUS_ONLINE), ("offline", STATUS_OFFLINE), ("已下架", STATUS_OFFLINE)):
        rows = mc.query(
            collection_name="products",
            filter=f'status == "{legacy}"',
            output_fields=ALL_FIELDS,
            limit=limit,
        )
        changes[f"legacy_{legacy}_found"] += len(rows)
        if not apply or not rows:
            continue
        updates = []
        for entity in rows:
            entity["status"] = desired
            entity["update_time"] = int(time.time())
            updates.append(entity)
        mc.upsert(collection_name="products", data=updates)
    return changes


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Write status changes to Milvus.")
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--range-size", type=int, default=int(os.environ.get("MILVUS_SCAN_RANGE_SIZE", "10000")))
    parser.add_argument("--query-limit", type=int, default=int(os.environ.get("MILVUS_SCAN_QUERY_LIMIT", "16384")))
    parser.add_argument("--max-id", type=int, default=0, help="Optional upper product_id_num scan bound.")
    args = parser.parse_args()

    readonly_url = os.environ.get("READONLY_DB_URL")
    if not readonly_url:
        raise SystemExit("READONLY_DB_URL is required")

    milvus_host = os.environ.get("MILVUS_HOST", "127.0.0.1")
    milvus_port = int(os.environ.get("MILVUS_PORT", "19530"))
    mc = MilvusClient(uri=f"http://{milvus_host}:{milvus_port}")
    mc.load_collection("products")
    pool = await create_pool(readonly_url)

    try:
        max_id = max(args.max_id, await max_cloud_id(pool))
        scanned = changed = 0
        counts = normalize_legacy_statuses(mc, args.apply, args.query_limit)
        pending = []

        async def flush():
            nonlocal changed
            if not pending:
                return
            ids = [int(row["product_id_num"]) for row in pending]
            cloud = await fetch_cloud_status(pool, ids)
            updates = []
            for row in pending:
                pid_int = int(row["product_id_num"])
                current = str(row.get("status") or "")
                desired = target_status(cloud.get(pid_int))
                if current in LEGACY_ONLINE and desired == STATUS_ONLINE:
                    desired = STATUS_ONLINE
                elif current in LEGACY_OFFLINE and desired == STATUS_OFFLINE:
                    desired = STATUS_OFFLINE
                if current == desired:
                    counts[f"kept_{desired}"] += 1
                    continue
                counts[f"{current or 'empty'}->{desired}"] += 1
                changed += 1
                if args.apply:
                    existing = mc.get(
                        collection_name="products",
                        ids=[str(row.get("product_id") or pid_int)],
                        output_fields=ALL_FIELDS,
                    )
                    if not existing:
                        counts["missing_in_milvus_get"] += 1
                        continue
                    entity = existing[0]
                    entity["product_id"] = str(entity.get("product_id") or pid_int)
                    entity["product_id_num"] = pid_int
                    entity["status"] = desired
                    entity["update_time"] = int(time.time())
                    updates.append(entity)
            if updates:
                mc.upsert(collection_name="products", data=updates)
            pending.clear()

        for row in scan_milvus(mc, max_id, args.range_size, args.query_limit):
            scanned += 1
            pending.append(row)
            if len(pending) >= args.batch_size:
                await flush()
        await flush()

        mode = "apply" if args.apply else "dry-run"
        print(f"mode={mode} scanned={scanned} changed={changed}")
        for key, value in sorted(counts.items()):
            print(f"{key}={value}")
    finally:
        pool.close()
        await pool.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
