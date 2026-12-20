"""按子目录运行迁移：agent/ → agent_db, product/ → ecommerce."""
import os
import sys
import asyncio
import aiomysql
from urllib.parse import urlparse, unquote
from pathlib import Path


MIGRATION_TARGETS = [
    {
        "dir": "agent",
        "env_url": "AGENT_DB_URL",
        "fallback_url": "mysql://agent:agent_pass@127.0.0.1:3308/agent_db",
    },
    {
        "dir": "product",
        "env_url": "LOCAL_PRODUCT_DB_URL",
        "fallback_url": "mysql://root:root_pass@127.0.0.1:3307/ecommerce",
    },
]

SELLER_SNAPSHOT_MISSING_COLS = [
    ("promotion_url",       "VARCHAR(1024) DEFAULT ''"),
    ("product_stock",       "VARCHAR(255) DEFAULT ''"),
    ("promotion_step",      "VARCHAR(255) DEFAULT ''"),
    ("promotion_price",     "VARCHAR(255) DEFAULT ''"),
    ("shop_phone",          "VARCHAR(500) DEFAULT ''"),
    ("sub_category_name",   "VARCHAR(128) DEFAULT ''"),
    ("brand_name",          "VARCHAR(255) DEFAULT ''"),
]

SELLER_SNAPSHOT_FIX_COL_TYPES = [
    ("product_stock_num", "BIGINT"),
    ("sales",             "BIGINT"),
]

PRODUCT_CACHE_MISSING_COLS = [
    ("source_synced_at", "DATETIME COMMENT '对应 seller_snapshot.synced_at'"),
    ("updated_at",       "DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
]


DAILY_REPORT_MISSING_COLS = [
    ("insightSummary", "TEXT NULL"),
    ("actionItems", "TEXT NULL"),
    ("categoryProducts", "MEDIUMTEXT NULL"),
]

DAILY_REPORT_FIX_COL_TYPES = [
    ("categoryProducts", "MEDIUMTEXT"),
]

AGENT_ID_MIGRATION_COLS = {
    "Favorite": [
        ("platformProductId", "VARCHAR(64) NULL"),
        ("sourceRowId", "INT NULL"),
    ],
    "GenerationHistory": [
        ("platformProductId", "VARCHAR(64) NULL"),
    ],
}

AGENT_ID_MIGRATION_INDEXES = [
    ("Favorite", "idx_Favorite_platformProductId", "platformProductId"),
    ("Favorite", "idx_Favorite_sourceRowId", "sourceRowId"),
    ("GenerationHistory", "idx_GenerationHistory_platformProductId", "platformProductId"),
]


AGENT_COLUMN_TYPE_FIXES = [
    ("MatchHistory", "darenId", "int", "ALTER TABLE MatchHistory MODIFY COLUMN darenId INT NULL"),
]


async def _ensure_agent_schema(conn):
    """Idempotently add DailyReport columns on MySQL versions without ADD COLUMN IF NOT EXISTS."""
    async with conn.cursor(aiomysql.DictCursor) as cur:
        for col_name, col_def in DAILY_REPORT_MISSING_COLS:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'DailyReport' "
                "AND COLUMN_NAME = %s",
                (col_name,),
            )
            row = await cur.fetchone()
            if row and row["cnt"] == 0:
                await cur.execute(f"ALTER TABLE DailyReport ADD COLUMN {col_name} {col_def}")
                print(f"  + column DailyReport.{col_name}")
        for col_name, target_type in DAILY_REPORT_FIX_COL_TYPES:
            await cur.execute(
                "SELECT DATA_TYPE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'DailyReport' "
                "AND COLUMN_NAME = %s",
                (col_name,),
            )
            row = await cur.fetchone()
            if row and row["DATA_TYPE"].upper() != target_type:
                await cur.execute(f"ALTER TABLE DailyReport MODIFY COLUMN {col_name} {target_type} NULL")
                print(f"  ~ column DailyReport.{col_name} {row['DATA_TYPE']} -> {target_type}")
        for table_name, columns in AGENT_ID_MIGRATION_COLS.items():
            for col_name, col_def in columns:
                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND COLUMN_NAME = %s",
                    (table_name, col_name),
                )
                row = await cur.fetchone()
                if row and row["cnt"] == 0:
                    await cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                    print(f"  + column {table_name}.{col_name}")
        for table_name, index_name, column_name in AGENT_ID_MIGRATION_INDEXES:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND INDEX_NAME = %s",
                (table_name, index_name),
            )
            row = await cur.fetchone()
            if row and row["cnt"] == 0:
                await cur.execute(f"CREATE INDEX {index_name} ON {table_name} ({column_name})")
                print(f"  + index {table_name}.{index_name}")
        for table_name, col_name, data_type, alter_sql in AGENT_COLUMN_TYPE_FIXES:
            await cur.execute(
                "SELECT IS_NULLABLE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                "AND COLUMN_NAME = %s AND DATA_TYPE = %s",
                (table_name, col_name, data_type),
            )
            row = await cur.fetchone()
            if row and row["IS_NULLABLE"] == "NO":
                await cur.execute(alter_sql)
                print(f"  ~ column {table_name}.{col_name} nullable")


async def _ensure_product_schema(conn):
    """幂等补齐缺失列 + 修正列类型（用 information_schema 判断）."""
    async with conn.cursor(aiomysql.DictCursor) as cur:
        # seller_snapshot 补列
        for col_name, col_def in SELLER_SNAPSHOT_MISSING_COLS:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'seller_snapshot' "
                "AND COLUMN_NAME = %s",
                (col_name,),
            )
            row = await cur.fetchone()
            if row and row["cnt"] == 0:
                sql = f"ALTER TABLE seller_snapshot ADD COLUMN {col_name} {col_def}"
                await cur.execute(sql)
                print(f"  + column seller_snapshot.{col_name}")

        # seller_snapshot 修正列类型 (INT -> BIGINT)
        for col_name, target_type in SELLER_SNAPSHOT_FIX_COL_TYPES:
            await cur.execute(
                "SELECT DATA_TYPE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'seller_snapshot' "
                "AND COLUMN_NAME = %s",
                (col_name,),
            )
            row = await cur.fetchone()
            if row and row["DATA_TYPE"].upper() != target_type:
                await cur.execute(
                    f"ALTER TABLE seller_snapshot MODIFY COLUMN {col_name} {target_type}"
                )
                print(f"  ~ column seller_snapshot.{col_name} {row['DATA_TYPE']} -> {target_type}")

        # product_cache 补列
        for col_name, col_def in PRODUCT_CACHE_MISSING_COLS:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'product_cache' "
                "AND COLUMN_NAME = %s",
                (col_name,),
            )
            row = await cur.fetchone()
            if row and row["cnt"] == 0:
                sql = f"ALTER TABLE product_cache ADD COLUMN {col_name} {col_def}"
                await cur.execute(sql)
                print(f"  + column product_cache.{col_name}")


async def _run_migrations_for_target(target: dict):
    if (
        target["dir"] == "product"
        and os.environ.get("RUN_PRODUCT_MIGRATIONS", "false").lower() not in {"1", "true", "yes"}
        and os.environ.get("LOCAL_PRODUCT_SYNC_ENABLED", "false").lower() not in {"1", "true", "yes"}
    ):
        print("  [product] SKIP: local product snapshot migrations disabled")
        return

    url = os.environ.get(target["env_url"], target["fallback_url"])
    u = urlparse(url)
    conn = await aiomysql.connect(
        host=u.hostname,
        port=u.port or 3306,
        user=unquote(u.username) if u.username else "",
        password=unquote(u.password) if u.password else "",
        db=u.path.lstrip("/"),
        autocommit=True,
        charset="utf8mb4",
    )
    migrations_dir = Path(__file__).parent.parent / "migrations" / target["dir"]
    if not migrations_dir.exists():
        print(f"  [SKIP] No migrations directory: {migrations_dir}")
        conn.close()
        return
    files = sorted(migrations_dir.glob("*.sql"))
    if not files:
        print(f"  [SKIP] No SQL files in {migrations_dir}")
        conn.close()
        return
    for f in files:
        print(f"  Applying: {target['dir']}/{f.name} → {u.path.lstrip('/')}")
        sql = f.read_text(encoding="utf-8")
        async with conn.cursor() as cur:
            await cur.execute(sql)

    # product 目标库: 幂等补齐缺失列 + 修正类型
    if target["dir"] == "agent":
        await _ensure_agent_schema(conn)
        print(f"  [agent] Schema ensured")

    if target["dir"] == "product":
        await _ensure_product_schema(conn)
        print(f"  [product] Schema ensured")

    conn.close()
    print(f"  [{target['dir']}] Done ({len(files)} files)")


async def run_migrations():
    failed = False
    for target in MIGRATION_TARGETS:
        try:
            await _run_migrations_for_target(target)
        except Exception as e:
            print(f"  [{target['dir']}] FAILED: {e}")
            failed = True
    if failed:
        print("FATAL: One or more migration targets failed.")
        sys.exit(1)
    print("All migrations done.")


if __name__ == "__main__":
    asyncio.run(run_migrations())
