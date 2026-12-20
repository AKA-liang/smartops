"""Trend snapshot collector - pulls from cloud product DB, writes to Agent DB."""

import asyncio
import json
import os
import time
from datetime import datetime, timezone

import structlog

logger = structlog.get_logger()

TREND_CACHE_VERSION_KEY = "trends:cache:version"
TREND_CACHE_LAST_SUCCESS_KEY = "trends:cache:last_success_at"
TREND_CACHE_LAST_ERROR_KEY = "trends:cache:last_error"
TREND_COLLECT_LOCK_KEY = "trends:collect:lock"
DEFAULT_TREND_COLLECT_INTERVAL_SECONDS = 10800
TREND_COLLECT_LOCK_TTL_SECONDS = 3600

_collect_lock = asyncio.Lock()


def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def _get_collect_interval_seconds():
    raw = os.environ.get("TREND_COLLECT_INTERVAL_SECONDS")
    if not raw:
        return DEFAULT_TREND_COLLECT_INTERVAL_SECONDS
    try:
        return max(60, int(raw))
    except ValueError:
        logger.warning("trend_collect_interval_invalid", value=raw)
        return DEFAULT_TREND_COLLECT_INTERVAL_SECONDS


def _decode_redis_value(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    return value


async def _get_redis():
    try:
        from routers.deps import get_redis

        return get_redis()
    except Exception as e:
        logger.warning("trend_redis_unavailable", error=str(e)[:100])
        return None


async def _acquire_redis_lock(redis):
    if redis is None:
        return None
    owner = f"{os.getpid()}:{time.time_ns()}"
    try:
        acquired = await redis.set(
            TREND_COLLECT_LOCK_KEY,
            owner,
            ex=TREND_COLLECT_LOCK_TTL_SECONDS,
            nx=True,
        )
        return owner if acquired else False
    except Exception as e:
        logger.warning("trend_collect_lock_failed", error=str(e)[:100])
        return None


async def _release_redis_lock(redis, owner):
    if redis is None or not owner:
        return
    try:
        current = _decode_redis_value(await redis.get(TREND_COLLECT_LOCK_KEY))
        if current == owner:
            await redis.delete(TREND_COLLECT_LOCK_KEY)
    except Exception as e:
        logger.warning("trend_collect_unlock_failed", error=str(e)[:100])


async def _record_collect_success(redis):
    if redis is None:
        return
    version = _utc_now_iso()
    try:
        await redis.set(TREND_CACHE_VERSION_KEY, version)
        await redis.set(TREND_CACHE_LAST_SUCCESS_KEY, version)
        await redis.delete(TREND_CACHE_LAST_ERROR_KEY)
    except Exception as e:
        logger.warning("trend_cache_version_write_failed", error=str(e)[:100])


async def _record_collect_error(redis, message):
    if redis is None:
        return
    payload = {"at": _utc_now_iso(), "error": str(message)[:300]}
    try:
        await redis.set(TREND_CACHE_LAST_ERROR_KEY, json.dumps(payload, ensure_ascii=False))
    except Exception as e:
        logger.warning("trend_cache_error_write_failed", error=str(e)[:100])


async def collect_snapshot():
    """Collect one snapshot per category from cloud product data, write via AgentPool."""
    from lib.product_read_repo import get_product_read_repo
    from lib.agent_pool import get_agent_pool

    if _collect_lock.locked():
        logger.warning("trend_collect_skipped", reason="local_lock_held")
        return {"status": "skipped", "reason": "collect_locked"}

    async with _collect_lock:
        redis = await _get_redis()
        redis_owner = await _acquire_redis_lock(redis)
        if redis_owner is False:
            logger.warning("trend_collect_skipped", reason="redis_lock_held")
            return {"status": "skipped", "reason": "collect_locked"}

        try:
            return await _collect_snapshot_unlocked(redis, get_product_read_repo, get_agent_pool)
        finally:
            await _release_redis_lock(redis, redis_owner)


async def _collect_snapshot_unlocked(redis, get_product_read_repo, get_agent_pool):
    logger.info("trend_collect_start")

    rows = None
    try:
        repo = get_product_read_repo()
        result = await repo.query("""
            SELECT
                category_name,
                COUNT(*) as product_count,
                AVG(COALESCE(NULLIF(product_price, 0), lowest_price)/100) as avg_price,
                AVG(CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2))/100) as avg_commission,
                AVG(sales) as avg_sales_30d,
                SUM(sales) as total_sales_30d,
                SUM(CASE WHEN update_time >= NOW() - INTERVAL 1 HOUR THEN 1 ELSE 0 END) as new_products_1h
            FROM regimental_activity_seller
            WHERE deleted = 0 AND product_online = 1
            GROUP BY category_name
        """)
        rows = result.rows
    except Exception as e:
        logger.error("trend_cloud_query_failed", error=str(e)[:200])
        await _record_collect_error(redis, f"cloud_query_failed: {e}")
        return {"status": "failed", "reason": "cloud_query_failed", "error": str(e)[:200]}

    if not rows:
        logger.warning("trend_no_data")
        await _record_collect_error(redis, "trend_no_data")
        return {"status": "failed", "reason": "no_data"}

    try:
        agent_pool = await get_agent_pool()
        params_list = [
            (
                row.get("category_name", ""),
                int(row.get("product_count", 0)),
                round(float(row.get("avg_price", 0) or 0), 2),
                round(float(row.get("avg_commission", 0) or 0), 2),
                round(float(row.get("avg_sales_30d", 0) or 0), 1),
                int(row.get("total_sales_30d", 0) or 0),
                int(row.get("new_products_1h", 0) or 0),
            )
            for row in rows
        ]
        await agent_pool.executemany(
            """INSERT INTO TrendSnapshot
               (snapshotTime, categoryName, productCount, avgPrice, avgCommission, avgSales30d, totalSales30d, newProducts1h)
               VALUES (NOW(), %s, %s, %s, %s, %s, %s, %s)""",
            params_list,
        )
        await _record_collect_success(redis)
        logger.info("trend_collect_done", categories=len(rows))
        return {"status": "collected", "categories": len(rows)}
    except Exception as e:
        logger.error("trend_write_failed", error=str(e)[:200])
        await _record_collect_error(redis, f"write_failed: {e}")
        return {"status": "failed", "reason": "write_failed", "error": str(e)[:200]}


async def trend_collector_loop():
    """Run trend collection on the configured interval."""
    interval_seconds = _get_collect_interval_seconds()
    logger.info(
        "trend_collector_started",
        interval_seconds=interval_seconds,
        interval_hours=round(interval_seconds / 3600, 2),
    )
    try:
        while True:
            try:
                await collect_snapshot()
            except Exception as e:
                logger.error("trend_collector_loop_error", error=str(e)[:200])
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("trend_collector_stopped")


async def clean_old_snapshots():
    """Remove snapshots older than 90 days."""
    from lib.agent_pool import get_agent_pool
    try:
        agent_pool = await get_agent_pool()
        await agent_pool.execute("DELETE FROM TrendSnapshot WHERE snapshotTime < NOW() - INTERVAL 90 DAY")
        logger.info("trend_cleanup_done")
    except Exception as e:
        logger.warning("trend_cleanup_failed", error=str(e)[:100])
