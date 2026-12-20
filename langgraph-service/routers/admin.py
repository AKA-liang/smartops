import json
import os
import asyncio
import time
from datetime import datetime, timezone
from email.utils import formatdate

import structlog
from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from lib.agent_pool import get_agent_pool
from lib.milvus_config import products_collection_name
from lib.readonly_pool import get_readonly_pool
from routers.deps import get_circuit_breaker, get_redis

logger = structlog.get_logger()

router = APIRouter()

_SYNC_COLLECTION = products_collection_name()
_SYNC_KEY_PREFIX = f"sync:{_SYNC_COLLECTION}"
CURSOR_KEY = f"{_SYNC_KEY_PREFIX}:incremental:cursor"
HEARTBEAT_KEY = f"{_SYNC_KEY_PREFIX}:worker:heartbeat"
RECONCILE_LOCK_KEY = f"{_SYNC_KEY_PREFIX}:reconcile:lock"
RECONCILE_KEY = f"{_SYNC_KEY_PREFIX}:daily:last_reconcile"
DESC_HASH_KEY = f"{_SYNC_KEY_PREFIX}:desc_hash"
STATS_KEY = f"{_SYNC_KEY_PREFIX}:stats"
COMPACTION_KEY = f"{_SYNC_KEY_PREFIX}:milvus:last_compaction"
DASHBOARD_CACHE_KEY = f"admin:dashboard:{_SYNC_COLLECTION}:v1"
DASHBOARD_CACHE_TTL_SECONDS = 600


def _safe_json_loads(raw, default=None):
    if raw is None:
        return default
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    try:
        return json.loads(raw)
    except Exception:
        return default


def _redis_text(value):
    if value is None:
        return None
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    return value


async def _delete_dashboard_cache(redis=None):
    redis = redis if redis is not None else get_redis()
    if redis is None:
        return
    try:
        await redis.delete(DASHBOARD_CACHE_KEY)
    except Exception as e:
        logger.warning("dashboard_cache_delete_failed", error=str(e)[:100])


def _iso_or_none(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    return str(value)


def _epoch(value) -> float:
    if not value:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except Exception:
        try:
            return datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
        except Exception:
            return 0.0


async def _cloud_product_stats():
    pool = await get_readonly_pool()
    row = await pool.query_one(
        "SELECT COUNT(*) AS total, "
        "SUM(deleted=0 AND product_online=1) AS online, "
        "SUM(deleted=0 AND product_online=0) AS offline, "
        "SUM(deleted=1) AS deleted, "
        "SUM(update_time >= NOW() - INTERVAL 1 HOUR) AS changes_1h, "
        "SUM(update_time >= NOW() - INTERVAL 24 HOUR) AS changes_24h, "
        "MAX(update_time) AS latest_update "
        "FROM regimental_activity_seller"
    )
    row = row or {}
    return {
        "status": "connected",
        "total": int(row.get("total") or 0),
        "online": int(row.get("online") or 0),
        "offline": int(row.get("offline") or 0),
        "deleted": int(row.get("deleted") or 0),
        "changes_1h": int(row.get("changes_1h") or 0),
        "changes_24h": int(row.get("changes_24h") or 0),
        "latest_update": _iso_or_none(row.get("latest_update")),
    }


async def _milvus_worker_hint(redis=None):
    if redis is None:
        return {}
    hints = {}
    try:
        heartbeat = _safe_json_loads(await redis.get(HEARTBEAT_KEY), {})
        stats = _safe_json_loads(await redis.get(STATS_KEY), {})
    except Exception as e:
        logger.warning("milvus_worker_hint_failed", error=str(e)[:120])
        return {}

    for payload in (stats, heartbeat):
        if not isinstance(payload, dict):
            continue
        milvus = payload.get("milvus")
        if isinstance(milvus, dict) and milvus.get("row_count") is not None:
            hints["physical_row_count"] = int(milvus.get("row_count") or 0)
        for key in ("milvus_active", "milvus_active_count", "active_count"):
            if payload.get(key) is not None:
                hints["active_count"] = int(payload.get(key) or 0)
        for key in ("milvus_logical", "milvus_logical_count", "logical_count"):
            if payload.get(key) is not None:
                hints["logical_count"] = int(payload.get(key) or 0)
    return hints


async def _milvus_counts(redis=None):
    from pymilvus import MilvusClient

    milvus_host = os.environ.get("MILVUS_HOST", "127.0.0.1")
    milvus_port = int(os.environ.get("MILVUS_PORT", "19530"))
    timeout = float(os.environ.get("MILVUS_STATS_TIMEOUT_SECONDS", "5"))
    hints = await _milvus_worker_hint(redis)
    count_mode = "collection_stats"
    stats_error = None

    def read_collection_stats():
        mc = MilvusClient(uri=f"http://{milvus_host}:{milvus_port}", timeout=timeout)
        collection = products_collection_name()
        try:
            mc.load_collection(collection)
        except Exception as e:
            logger.warning("milvus_load_collection_failed", error=str(e)[:120])
        return mc.get_collection_stats(collection)

    try:
        stats = await asyncio.wait_for(asyncio.to_thread(read_collection_stats), timeout=timeout + 1)
        physical = int(stats.get("row_count", 0) or 0)
    except Exception as e:
        stats_error = str(e)[:120] or e.__class__.__name__
        physical = hints.get("physical_row_count")
        count_mode = "sync_worker_hint"
        if physical is None:
            raise
        logger.warning("milvus_collection_stats_failed", error=stats_error)

    # Avoid filtered Milvus count queries on dashboard paths. They are too
    # expensive on large collections; exact drift checks belong to reconcile.
    logical = int(hints.get("logical_count") or physical or 0)
    active = int(hints.get("active_count") or logical or 0)
    bloat_ratio = round(physical / logical, 6) if logical > 0 else 0.0
    return {
        "status": "connected",
        "total_vectors": active,
        "active_count": active,
        "logical_count": logical,
        "physical_row_count": physical,
        "storage_bloat_ratio": bloat_ratio,
        "count_mode": count_mode,
        "count_approximate": True,
        "stats_error": stats_error,
    }




async def _sync_cursor_from_mysql():
    try:
        pool = await get_agent_pool()
        rows = await pool.query("SELECT cursor_ts, cursor_id, updated_at FROM sync_cursor WHERE id = 1")
        if not rows:
            return None
        row = rows[0]
        return {
            "ts": _iso_or_none(row.get("cursor_ts")),
            "id": str(row.get("cursor_id") or "0"),
            "updated_at": _iso_or_none(row.get("updated_at")),
            "source": "mysql",
        }
    except Exception as e:
        logger.warning("sync_cursor_mysql_fallback_failed", error=str(e)[:120])
        return None


async def _latest_reconcile_report(report_type: str = "full_reconcile"):
    try:
        pool = await get_agent_pool()
        rows = await pool.query(
            "SELECT id, report_type, report_data, created_at "
            "FROM reconcile_report WHERE report_type = %s ORDER BY created_at DESC, id DESC LIMIT 1",
            (report_type,),
        )
        if not rows:
            return None
        row = rows[0]
        data = _safe_json_loads(row.get("report_data"), {})
        return {
            "id": row.get("id"),
            "report_type": row.get("report_type"),
            "created_at": _iso_or_none(row.get("created_at")),
            "data": data,
        }
    except Exception as e:
        logger.warning("latest_reconcile_report_failed", error=str(e)[:120])
        return None


async def _sync_worker_state(redis):
    if redis is None:
        return {"status": "no_redis", "error": "Redis not initialized"}

    stats_raw = await redis.get(STATS_KEY)
    cursor_raw = await redis.get(CURSOR_KEY)
    reconcile_raw = await redis.get(RECONCILE_KEY)
    heartbeat_raw = await redis.get(HEARTBEAT_KEY)
    compaction_raw = await redis.get(COMPACTION_KEY)
    lock_val = await redis.get(RECONCILE_LOCK_KEY)
    lock_ttl = await redis.ttl(RECONCILE_LOCK_KEY)
    desc_hash_count = await redis.hlen(DESC_HASH_KEY)

    cursor = _safe_json_loads(cursor_raw)
    cursor_source = "redis" if cursor else None
    if not cursor:
        cursor = await _sync_cursor_from_mysql()
        cursor_source = cursor.get("source") if cursor else None
    elif isinstance(cursor, dict):
        cursor["source"] = "redis"

    report = await _latest_reconcile_report()
    heartbeat = _safe_json_loads(heartbeat_raw, {})

    return {
        "status": "active" if stats_raw or heartbeat_raw or cursor else "no_data",
        "stats": _safe_json_loads(stats_raw, {}),
        "cursor": cursor or {},
        "cursor_source": cursor_source,
        "last_reconcile": _redis_text(reconcile_raw),
        "latest_reconcile_report": report,
        "reconcile_lock": {
            "locked": bool(lock_val),
            "owner": _redis_text(lock_val),
            "ttl_seconds": max(0, int(lock_ttl or 0)),
        },
        "reconcile_dry_run": os.environ.get("RECONCILE_DRY_RUN", "true").lower() == "true",
        "heartbeat": heartbeat,
        "last_compaction": _safe_json_loads(compaction_raw, {}),
        "desc_hash_count": desc_hash_count,
    }


async def _build_dashboard():
    result = {
        "source_db": {"status": "unknown", "error": None},
        "cloud_db": {"status": "unknown", "error": None},
        "local_mysql": {"status": "unknown", "error": None},
        "milvus": {"status": "unknown", "error": None},
        "sync_worker": {"status": "unknown", "error": None},
        "timestamp": time.time(),
    }

    try:
        cloud = await _cloud_product_stats()
        result["source_db"] = cloud
        result["cloud_db"] = cloud
    except Exception as e:
        result["source_db"]["error"] = str(e)[:120]
        result["cloud_db"]["error"] = str(e)[:120]

    try:
        agent_pool = await get_agent_pool()
        user_count = (await agent_pool.query("SELECT COUNT(*) AS cnt FROM User"))[0]["cnt"]
        conv_count = (await agent_pool.query("SELECT COUNT(*) AS cnt FROM Conversation"))[0]["cnt"]
        msg_count = (await agent_pool.query("SELECT COUNT(*) AS cnt FROM Message"))[0]["cnt"]
        result["local_mysql"] = {
            "status": "connected",
            "users": int(user_count or 0),
            "conversations": int(conv_count or 0),
            "messages": int(msg_count or 0),
        }
    except Exception as e:
        result["local_mysql"]["error"] = str(e)[:120]

    try:
        result["milvus"] = await _milvus_counts(get_redis())
    except Exception as e:
        result["milvus"]["error"] = str(e)[:120]

    try:
        result["sync_worker"] = await _sync_worker_state(get_redis())
    except Exception as e:
        result["sync_worker"]["error"] = str(e)[:120]

    return result


@router.get("/admin/dashboard")
async def get_dashboard():
    """Aggregate system status for the data analysis dashboard."""
    redis = get_redis()
    if redis is not None:
        try:
            cached = await redis.get(DASHBOARD_CACHE_KEY)
            payload = _safe_json_loads(cached)
            if isinstance(payload, dict):
                return payload
        except Exception as e:
            logger.warning("dashboard_cache_read_failed", error=str(e)[:100])

    result = await _build_dashboard()

    if redis is not None:
        try:
            await redis.set(
                DASHBOARD_CACHE_KEY,
                json.dumps(result, ensure_ascii=False),
                ex=DASHBOARD_CACHE_TTL_SECONDS,
            )
        except Exception as e:
            logger.warning("dashboard_cache_write_failed", error=str(e)[:100])

    return result


@router.get("/admin/circuit-breaker")
async def get_circuit_breaker_status():
    cb = get_circuit_breaker()
    if cb is None:
        return {"status": "unavailable"}
    return await cb.status()


@router.post("/admin/circuit-breaker/reset")
async def reset_circuit_breaker(key: str = "db"):
    cb = get_circuit_breaker()
    if cb is None:
        raise HTTPException(503)
    await cb.reset(key)
    return {"status": "reset", "key": key}


@router.get("/admin/costs")
async def get_costs():
    from lib.cost_tracker import get_cost_tracker

    tracker = get_cost_tracker()
    return {"daily_total": tracker.daily_total, "over_budget": tracker.over_budget}


@router.post("/admin/dashboard/trigger-reconcile")
async def trigger_reconcile():
    redis = get_redis()
    if redis is None:
        raise HTTPException(503, detail="Redis not available")
    await redis.delete(RECONCILE_KEY)
    await _delete_dashboard_cache(redis)
    logger.info("reconcile_triggered_manually")
    return {
        "status": "triggered",
        "message": "Reconciliation will run on next poll cycle (within 300s)",
        "reconcile_status": await reconcile_status(),
    }


@router.get("/admin/dashboard/reconcile-status")
async def reconcile_status():
    redis = get_redis()
    if redis is None:
        raise HTTPException(503, detail="Redis not available")
    lock_val = await redis.get(RECONCILE_LOCK_KEY)
    lock_ttl = await redis.ttl(RECONCILE_LOCK_KEY)
    heartbeat = _safe_json_loads(await redis.get(HEARTBEAT_KEY), {})
    report = await _latest_reconcile_report()
    return {
        "in_progress": bool(lock_val),
        "lock_owner": _redis_text(lock_val),
        "lock_ttl_seconds": max(0, int(lock_ttl or 0)),
        "last_reconcile": _redis_text(await redis.get(RECONCILE_KEY)),
        "latest_reconcile_report": report,
        "reconcile_dry_run": os.environ.get("RECONCILE_DRY_RUN", "true").lower() == "true",
        "last_error": heartbeat.get("last_error") if isinstance(heartbeat, dict) else None,
    }


@router.post("/admin/dashboard/reset-cursor")
async def reset_cursor():
    redis = get_redis()
    if redis is None:
        raise HTTPException(503, detail="Redis not available")
    try:
        pool = await get_readonly_pool()
        row = await pool.query_one(
            "SELECT update_time AS ts, id FROM regimental_activity_seller "
            "ORDER BY update_time DESC, id DESC LIMIT 1"
        )
        ts = _iso_or_none(row.get("ts")) if row and row.get("ts") else "1970-01-01 00:00:00"
        cursor_id = str(row.get("id") or "0") if row else "0"
    except Exception as e:
        raise HTTPException(503, detail=f"Cloud DB error: {e}")

    cursor = {"ts": ts, "id": cursor_id}
    await redis.set(CURSOR_KEY, json.dumps(cursor))
    await _delete_dashboard_cache(redis)
    try:
        agent_pool = await get_agent_pool()
        await agent_pool.execute(
            "INSERT INTO sync_cursor (id, cursor_ts, cursor_id) VALUES (1, %s, %s) "
            "ON DUPLICATE KEY UPDATE cursor_ts = VALUES(cursor_ts), cursor_id = VALUES(cursor_id)",
            (cursor["ts"], int(cursor["id"])),
        )
    except Exception as e:
        raise HTTPException(503, detail=f"MySQL cursor write failed: {e}")
    logger.info("cursor_reset", cursor=cursor)
    return {"status": "reset", "cursor": {**cursor, "source": "redis+mysql"}}


@router.post("/admin/dashboard/check-sync")
async def check_sync():
    try:
        cloud = await _cloud_product_stats()
        milvus = await _milvus_counts(get_redis())
        source_total = int(cloud["total"])
        milvus_active = int(milvus["active_count"])
        milvus_logical = int(milvus["logical_count"])
        milvus_physical = int(milvus["physical_row_count"])
        result = {
            "local_online": int(cloud["online"]),
            "local_total": source_total,
            "milvus_total": milvus_active,
            "milvus_active": milvus_active,
            "milvus_active_count": milvus_active,
            "milvus_logical": milvus_logical,
            "milvus_logical_count": milvus_logical,
            "milvus_physical": milvus_physical,
            "milvus_physical_row_count": milvus_physical,
            "storage_bloat_ratio": milvus.get("storage_bloat_ratio", 0),
            "gap": source_total - milvus_active,
            "coverage_pct": round(milvus_active * 100 / source_total, 1) if source_total > 0 else 0,
            "status": "ok" if abs(source_total - milvus_active) < 500 else "drift_detected",
            "source_online": int(cloud["online"]),
            "cloud_online": int(cloud["online"]),
            "source_total": source_total,
            "cloud_total": source_total,
            "source_gap": source_total - milvus_active,
            "cloud_gap": source_total - milvus_active,
            "cloud_status_counts": {
                "online": int(cloud["online"]),
                "offline": int(cloud["offline"]),
                "deleted": int(cloud["deleted"]),
            },
        }
        return result
    except Exception as e:
        raise HTTPException(503, detail=str(e))


@router.get("/metrics")
async def metrics():
    redis = get_redis()
    lines = []

    def gauge(name, value, help_text):
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")
        lines.append(f"{name} {value}")

    def counter(name, value, help_text):
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} counter")
        lines.append(f"{name} {value}")

    try:
        cloud = await _cloud_product_stats()
        milvus = await _milvus_counts(redis)
        worker = await _sync_worker_state(redis)
        cursor = worker.get("cursor") or {}
        heartbeat = worker.get("heartbeat") or {}
        stats = worker.get("stats") or {}
        report = worker.get("latest_reconcile_report") or {}
        report_data = report.get("data") or {}
        compaction = worker.get("last_compaction") or {}

        cursor_lag = -1
        if cursor.get("ts") and cloud.get("latest_update"):
            cursor_lag = max(0, int(_epoch(cloud["latest_update"]) - _epoch(cursor["ts"])))

        heartbeat_age = -1
        if isinstance(heartbeat, dict) and heartbeat.get("updated_at"):
            heartbeat_age = max(0, int(time.time() - _epoch(heartbeat["updated_at"])))

        last_success = 0
        if report_data.get("status") == "success" and report.get("created_at"):
            last_success = int(_epoch(report["created_at"]))
        elif worker.get("last_reconcile"):
            last_success = int(_epoch(worker["last_reconcile"]))

        gauge("smartops_sync_cursor_lag_seconds", cursor_lag, "Cloud latest update minus incremental cursor timestamp.")
        gauge("smartops_sync_cloud_gap", int(cloud["total"]) - int(milvus["active_count"]), "Cloud product rows minus Milvus indexed rows.")
        gauge("smartops_sync_source_gap", int(cloud["total"]) - int(milvus["active_count"]), "Cloud product rows minus Milvus indexed rows.")
        gauge("smartops_milvus_active_count", int(milvus["active_count"]), "Milvus indexed product row count.")
        gauge("smartops_milvus_logical_count", int(milvus["logical_count"]), "Approximate logical Milvus entity count for dashboard monitoring.")
        gauge("smartops_milvus_physical_row_count", int(milvus["physical_row_count"]), "Physical Milvus row_count including old/deleted segments.")
        gauge("smartops_milvus_storage_bloat_ratio", milvus.get("storage_bloat_ratio", 0), "Milvus physical row count divided by logical count.")
        gauge("smartops_milvus_compaction_last_error", 1 if compaction.get("status") == "failed" else 0, "Whether the last Milvus compaction attempt failed.")
        gauge("smartops_sync_worker_heartbeat_age_seconds", heartbeat_age, "Seconds since sync worker heartbeat update.")
        gauge("smartops_sync_reconcile_last_success_timestamp", last_success, "Unix timestamp for last successful reconcile report.")
        gauge("smartops_sync_reconcile_lock_ttl_seconds", int((worker.get("reconcile_lock") or {}).get("ttl_seconds") or 0), "Remaining reconcile lock TTL in seconds.")
        counter("smartops_sync_errors_total", int(stats.get("errors") or 0), "Sync worker accumulated errors.")
        gauge("smartops_sync_metrics_error", 0, "Whether this metrics scrape hit a collection error.")
    except Exception as e:
        logger.warning("metrics_collect_failed", error=str(e)[:120])
        gauge("smartops_sync_metrics_error", 1, "Whether this metrics scrape hit a collection error.")

    body = "\n".join(lines) + "\n"
    return PlainTextResponse(
        body,
        media_type="text/plain; version=0.0.4",
        headers={"Date": formatdate(timeval=None, localtime=False, usegmt=True)},
    )


@router.get("/admin/dashboard/logs")
async def get_dashboard_logs(type: str = "sync", limit: int = 20):
    pool = await get_agent_pool()
    if type == "milvus":
        rows = await pool.query("SELECT * FROM MilvusOpLog ORDER BY createdAt DESC LIMIT %s", (limit,))
        return [{
            "id": r["id"], "operationType": r["operationType"],
            "collectionName": r["collectionName"], "resultCount": r["resultCount"],
            "latencyMs": r["latencyMs"], "success": bool(r["success"]),
            "errorMsg": r["errorMsg"], "createdAt": str(r["createdAt"]),
        } for r in rows]
    rows = await pool.query("SELECT * FROM SqlQueryLog ORDER BY createdAt DESC LIMIT %s", (limit,))
    return [{
        "id": r["id"], "module": r["module"], "operationType": r["operationType"],
        "tableName": r["tableName"], "latencyMs": r["latencyMs"],
        "rowCount": r["rowCount"], "success": bool(r["success"]),
        "errorMsg": r["errorMsg"], "createdAt": str(r["createdAt"]),
    } for r in rows]
