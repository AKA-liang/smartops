"""
蝉妈妈采集服务本地验收检查。

只检查本地服务和数据库状态，不访问蝉妈妈外部 API。
"""
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
import sqlalchemy as sa


DB_URL = os.getenv("CHANMAMA_DB_URL", "mysql+pymysql://root:root_pass@mysql-readonly:3306/chanmama")
SERVICE_URL = os.getenv("CHANMAMA_SERVICE_URL", "http://127.0.0.1:8900")
SESSION_FILE = Path(os.getenv("CHANMAMA_SESSION_FILE", "/app/capture/session.json"))
CST = timezone(timedelta(hours=8))


def ok(label: str, detail: str = ""):
    print(f"[OK] {label}{': ' + detail if detail else ''}")


def fail(label: str, detail: str = ""):
    print(f"[FAIL] {label}{': ' + detail if detail else ''}")
    raise SystemExit(1)


def check_service():
    try:
        health = requests.get(f"{SERVICE_URL}/health", timeout=5).json()
    except Exception as exc:
        fail("service health", str(exc))
    if health.get("status") != "ok":
        fail("service health", str(health))
    ok("service health")

    status = requests.get(f"{SERVICE_URL}/sync/status?limit=1", timeout=5).json()
    if status.get("status") != "ok" or "running" not in status or "cooldown" not in status:
        fail("sync status shape", str(status)[:300])
    for task in ("product_rank", "daren", "aweme", "shop", "live", "pipeline"):
        if task not in status["running"]:
            fail("sync status running tasks", str(status["running"]))
    pipeline_status = requests.get(f"{SERVICE_URL}/sync/pipeline/status", timeout=5).json()
    if pipeline_status.get("status") != "ok" or "pipeline" not in pipeline_status or "scheduler" not in pipeline_status:
        fail("pipeline status shape", str(pipeline_status)[:300])
    session = status.get("session") or {}
    if "has_token" not in session or "expires_at" not in session:
        fail("sync status session shape", str(session))
    ok("sync status shape", f"running={status['running']}, cooldown_active={status['cooldown'].get('active')}")


def check_db():
    engine = sa.create_engine(DB_URL)
    required_tables = {
        "chanmama_product_rank",
        "chanmama_product",
        "chanmama_shop",
        "chanmama_aweme",
        "chanmama_aweme_rank",
        "chanmama_daren",
        "chanmama_daren_snapshot",
        "chanmama_shop_rank",
        "chanmama_shop_clean_rank",
        "chanmama_live_room",
        "chanmama_live_rank",
        "chanmama_sync_log",
        "chanmama_pipeline_run",
        "chanmama_pipeline_step",
    }

    with engine.connect() as conn:
        rows = conn.execute(sa.text("SHOW TABLES")).fetchall()
        tables = {row[0] for row in rows}
        missing = sorted(required_tables - tables)
        if missing:
            fail("required tables", ",".join(missing))
        ok("required tables", f"{len(required_tables)} tables")

        bad_groups = conn.execute(sa.text("""
            SELECT COUNT(*) FROM (
                SELECT rank_date, category, COUNT(*) cnt, MIN(`rank`) min_rank, MAX(`rank`) max_rank
                FROM chanmama_product_rank
                GROUP BY rank_date, category
                HAVING cnt > 100 OR min_rank <> 1 OR max_rank <> cnt
            ) t
        """)).scalar()
        if bad_groups:
            fail("product rank snapshot invariant", f"bad_groups={bad_groups}")
        ok("product rank snapshot invariant")

        latest_rank_date = conn.execute(sa.text("SELECT MAX(rank_date) FROM chanmama_product_rank")).scalar()
        expected_latest = datetime.now(CST).date() - timedelta(days=1)
        if latest_rank_date != expected_latest:
            fail("product rank latest date", f"latest={latest_rank_date}, expected={expected_latest}")
        ok("product rank latest date", str(latest_rank_date))

        latest_coverage = conn.execute(sa.text("""
            SELECT COUNT(DISTINCT category) cats, COUNT(*) rows_count
            FROM chanmama_product_rank
            WHERE rank_date = :rank_date
        """), {"rank_date": latest_rank_date}).mappings().one()
        if latest_coverage["cats"] != 26:
            fail("product rank latest coverage", str(dict(latest_coverage)))
        ok(
            "product rank latest coverage",
            f"rank_date={latest_rank_date}, cats={latest_coverage['cats']}, rows={latest_coverage['rows_count']}",
        )

        pipeline_success = conn.execute(sa.text("""
            SELECT COUNT(*)
            FROM chanmama_pipeline_run
            WHERE target_date = :rank_date AND status = 'success'
        """), {"rank_date": latest_rank_date}).scalar()
        if not pipeline_success:
            fail("pipeline success for latest date", f"rank_date={latest_rank_date}")
        ok("pipeline success for latest date", str(latest_rank_date))

        product_count = conn.execute(sa.text("SELECT COUNT(*) FROM chanmama_product")).scalar()
        if product_count < 1:
            fail("product detail cache", "empty")
        ok("product detail cache", f"{product_count} products")

        negative_aweme_counts = conn.execute(sa.text("""
            SELECT COUNT(*) FROM chanmama_aweme
            WHERE like_count < 0 OR comment_count < 0 OR share_count < 0 OR collect_count < 0 OR play_count < 0
        """)).scalar()
        if negative_aweme_counts:
            fail("aweme non-negative counts", f"bad_rows={negative_aweme_counts}")
        ok("aweme non-negative counts")

        negative_daren_metrics = conn.execute(sa.text("""
            SELECT COUNT(*) FROM chanmama_daren
            WHERE gmv_30_num < 0 OR volume_30_num < 0
        """)).scalar()
        if negative_daren_metrics:
            fail("daren invalid metric cleanup", f"bad_rows={negative_daren_metrics}")
        ok("daren invalid metric cleanup")

        aweme_rank_rows = conn.execute(sa.text("SELECT COUNT(*) FROM chanmama_aweme_rank")).scalar()
        if aweme_rank_rows:
            bad_aweme_rank_groups = conn.execute(sa.text("""
                SELECT COUNT(*) FROM (
                    SELECT rank_date, category_group, COUNT(*) cnt, MIN(`rank`) min_rank, MAX(`rank`) max_rank
                    FROM chanmama_aweme_rank
                    GROUP BY rank_date, category_group
                    HAVING cnt > 100 OR min_rank <> 1 OR max_rank <> cnt
                ) t
            """)).scalar()
            if bad_aweme_rank_groups:
                fail("aweme rank snapshot invariant", f"bad_groups={bad_aweme_rank_groups}")
            missing_category_meta = conn.execute(sa.text("""
                SELECT COUNT(*) FROM chanmama_aweme_rank
                WHERE category_source = '' OR category_confidence IS NULL OR category_version = ''
            """)).scalar()
            if missing_category_meta:
                fail("aweme category metadata", f"bad_rows={missing_category_meta}")
        ok("aweme rank snapshot", f"{aweme_rank_rows} rows")

        negative_shop_counts = conn.execute(sa.text("""
            SELECT COUNT(*) FROM chanmama_shop
            WHERE amount_30_cmm < 0 OR volume_30_cmm < 0 OR product_num < 0
               OR author_count_30 < 0 OR aweme_count_30 < 0 OR live_count_30 < 0
        """)).scalar()
        if negative_shop_counts:
            fail("shop non-negative counts", f"bad_rows={negative_shop_counts}")
        ok("shop non-negative counts")

        bad_shop_clean_duplicates = conn.execute(sa.text("""
            SELECT COUNT(*) FROM (
                SELECT rank_date, shop_id, COUNT(*) cnt
                FROM chanmama_shop_clean_rank
                GROUP BY rank_date, shop_id
                HAVING cnt > 1
            ) t
        """)).scalar()
        if bad_shop_clean_duplicates:
            fail("shop clean rank unique shops", f"bad_rows={bad_shop_clean_duplicates}")
        ok("shop clean rank unique shops")

        bad_shop_clean_rank = conn.execute(sa.text("""
            SELECT COUNT(*) FROM (
                SELECT rank_date, COUNT(*) cnt, MIN(`rank`) min_rank, MAX(`rank`) max_rank
                FROM chanmama_shop_clean_rank
                GROUP BY rank_date
                HAVING min_rank <> 1 OR max_rank <> cnt
            ) t
        """)).scalar()
        if bad_shop_clean_rank:
            fail("shop clean rank continuity", f"bad_dates={bad_shop_clean_rank}")
        ok("shop clean rank continuity")

        latest_shop_rank_date = conn.execute(sa.text("SELECT MAX(rank_date) FROM chanmama_shop_rank")).scalar()
        if latest_shop_rank_date:
            shop_counts = conn.execute(sa.text("""
                SELECT
                    (SELECT COUNT(DISTINCT shop_id) FROM chanmama_shop_rank WHERE rank_date = :rank_date) AS raw_shops,
                    (SELECT COUNT(*) FROM chanmama_shop_clean_rank WHERE rank_date = :rank_date) AS clean_shops,
                    (SELECT COALESCE(SUM(amount_30_cmm), 0) FROM chanmama_shop_clean_rank WHERE rank_date = :rank_date) AS clean_amount
            """), {"rank_date": latest_shop_rank_date}).mappings().one()
            if int(shop_counts["raw_shops"] or 0) != int(shop_counts["clean_shops"] or 0):
                fail("shop clean rank dedupe count", str(dict(shop_counts)))
            if float(shop_counts["clean_amount"] or 0) <= 0:
                fail("shop clean rank amount mapping", str(dict(shop_counts)))
            ok("shop clean rank dedupe count", f"rank_date={latest_shop_rank_date}, shops={shop_counts['clean_shops']}")
            ok("shop clean rank amount mapping", f"amount={shop_counts['clean_amount']}")

        negative_live_counts = conn.execute(sa.text("""
            SELECT COUNT(*) FROM chanmama_live_room
            WHERE sales_amount < 0 OR sales_volume < 0 OR online_count < 0
        """)).scalar()
        if negative_live_counts:
            fail("live non-negative counts", f"bad_rows={negative_live_counts}")
        ok("live non-negative counts")


def check_session():
    if not SESSION_FILE.exists():
        fail("session file", str(SESSION_FILE))
    if SESSION_FILE.stat().st_size < 100:
        fail("session file", "too small")
    ok("session file", str(SESSION_FILE))


def main():
    check_service()
    check_db()
    check_session()
    print("ACCEPTANCE_CHECK=PASS")


if __name__ == "__main__":
    main()
