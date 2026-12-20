"""只读诊断脚本：检查 agent_db 和 ecommerce 的表结构和数据状态。
作为施工前置门禁——不通过不允许迁移和切流。
"""
import os
import sys
import asyncio
import aiomysql
from urllib.parse import urlparse, unquote


AGENT_DB_URL = os.environ.get("AGENT_DB_URL", "mysql://agent:agent_pass@127.0.0.1:3308/agent_db")
LOCAL_PRODUCT_DB_URL = os.environ.get("LOCAL_PRODUCT_DB_URL", "mysql://root:root_pass@127.0.0.1:3307/ecommerce")

PRODUCT_TABLES = ["seller_snapshot", "detail_snapshot", "sku_snapshot", "product_cache"]

SELLER_SNAPSHOT_EXPECTED_COLS = [
    "id", "product_id", "product_name", "sub_product_name", "category_name",
    "shop_name", "shop_id", "product_online", "deleted", "product_price",
    "highest_price", "lowest_price", "cos_fee", "product_stock_num",
    "commission_rate", "common_commission_rate", "service_rate", "sales",
    "payment_num", "payment_amount", "settlement_num", "settlement_amount",
    "dsr", "logistics_info", "product_img", "activity_name", "free_sample",
    "free_sample_condition", "data_from", "update_time", "create_time",
    "promotion_url", "product_stock", "promotion_step", "promotion_price",
    "shop_phone", "sub_category_name", "brand_name", "synced_at",
]


async def _get_columns(conn, table_name: str) -> set:
    async with conn.cursor(aiomysql.DictCursor) as cur:
        await cur.execute(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
            (table_name,),
        )
        return {r["COLUMN_NAME"] for r in await cur.fetchall()}


async def _check_db(conn, label: str, is_product_db: bool) -> dict:
    result = {"label": label, "tables": {}, "errors": []}
    tables_to_check = PRODUCT_TABLES if is_product_db else PRODUCT_TABLES

    for table in tables_to_check:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                (table,),
            )
            row = await cur.fetchone()
        exists = row["cnt"] > 0 if row else False

        if is_product_db and not exists:
            result["errors"].append(f"MISSING: {table}")
        elif not is_product_db and exists:
            result["errors"].append(f"WRONG_DB: {table} 不应出现在 {label} 中")

        if exists:
            cols = await _get_columns(conn, table)
            result["tables"][table] = {"exists": True, "columns": sorted(cols)}

            if table == "seller_snapshot":
                missing = [c for c in SELLER_SNAPSHOT_EXPECTED_COLS if c not in cols]
                if missing:
                    result["errors"].append(f"MISSING_COLS seller_snapshot: {missing}")

            if table == "product_cache":
                if "source_synced_at" not in cols:
                    result["errors"].append("MISSING_COLS product_cache: source_synced_at")

    if is_product_db and "seller_snapshot" in result["tables"]:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot")
            row = await cur.fetchone()
            result["seller_total"] = row["cnt"] if row else 0
            await cur.execute("SELECT COUNT(*) AS cnt FROM seller_snapshot WHERE deleted=0 AND product_online=1")
            row = await cur.fetchone()
            result["seller_online"] = row["cnt"] if row else 0
            await cur.execute("SELECT MAX(synced_at) AS ts FROM seller_snapshot")
            row = await cur.fetchone()
            result["seller_latest_synced"] = str(row["ts"]) if row and row["ts"] else None

    if not is_product_db:
        for agent_table in ["sync_cursor", "reconcile_temp", "LangGraphCheckpoints"]:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                    (agent_table,),
                )
                row = await cur.fetchone()
            has = row["cnt"] > 0 if row else False
            result["tables"][agent_table] = {"exists": has}
            if not has:
                result["errors"].append(f"MISSING: {agent_table}")

    return result


async def main():
    passed = True

    # 检查 agent_db
    ua = urlparse(AGENT_DB_URL)
    agent_conn = await aiomysql.connect(
        host=ua.hostname, port=ua.port or 3306,
        user=unquote(ua.username) if ua.username else "",
        password=unquote(ua.password) if ua.password else "",
        db=ua.path.lstrip("/"), autocommit=True, charset="utf8mb4",
    )
    agent_result = await _check_db(agent_conn, "agent_db", is_product_db=False)
    agent_conn.close()

    print(f"\n=== agent_db ({ua.path.lstrip('/')}) ===")
    for name, info in agent_result["tables"].items():
        status = "EXISTS" if info["exists"] else "NOT_FOUND"
        print(f"  {name}: {status}")
    for err in agent_result["errors"]:
        print(f"  ERROR: {err}")
        passed = False

    # 检查 ecommerce
    ul = urlparse(LOCAL_PRODUCT_DB_URL)
    product_conn = await aiomysql.connect(
        host=ul.hostname, port=ul.port or 3306,
        user=unquote(ul.username) if ul.username else "",
        password=unquote(ul.password) if ul.password else "",
        db=ul.path.lstrip("/"), autocommit=True, charset="utf8mb4",
    )
    product_result = await _check_db(product_conn, "ecommerce", is_product_db=True)
    product_conn.close()

    print(f"\n=== ecommerce ({ul.path.lstrip('/')}) ===")
    for name, info in product_result["tables"].items():
        if isinstance(info, dict) and info.get("exists"):
            cols_str = ", ".join(info.get("columns", []))
            print(f"  {name}: EXISTS ({len(info['columns'])} cols)")
        elif isinstance(info, dict):
            print(f"  {name}: NOT_FOUND")
    if "seller_total" in product_result:
        print(f"  seller_snapshot total: {product_result['seller_total']}")
        print(f"  seller_snapshot online: {product_result['seller_online']}")
        print(f"  seller_snapshot latest_synced: {product_result['seller_latest_synced']}")
    for err in product_result["errors"]:
        print(f"  ERROR: {err}")
        passed = False

    print(f"\n{'PASS' if passed else 'FAIL'}: check_schema")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    asyncio.run(main())
