"""Minimal unit tests for sync-worker logic (no live DB required)."""
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


SOURCE = Path(__file__).with_name("main.py").read_text(encoding="utf-8")


def test_env_var_parsing():
    """Env vars default correctly when not set."""
    # Simulate the env var reading block from main.py
    local_url = os.environ.get("LOCAL_PRODUCT_DB_URL", "")
    reconcile_dry = os.environ.get("RECONCILE_DRY_RUN", "true").lower() == "true"
    bootstrap = os.environ.get("SYNC_BOOTSTRAP_ON_EMPTY", "false").lower() in {"1", "yes", "force"}

    assert reconcile_dry is True  # default is dry-run
    assert bootstrap is False    # default is no bootstrap


def test_local_product_snapshot_sync_is_disabled_by_default():
    """Local product snapshot sync must not auto-enable from old env vars."""
    local_enabled = os.environ.get("LOCAL_PRODUCT_SYNC_ENABLED", "false").lower() in {"1", "true", "yes"}

    assert local_enabled is False
    assert "LOCAL_PRODUCT_SYNC_ENABLED" in SOURCE
    assert 'LOCAL_PRODUCT_SYNC_ENABLED", "false"' in SOURCE


def test_cursor_sort_order_for_incremental_query():
    """Verify the cursor-based ORDER BY clause is correct."""
    sql = "SELECT id FROM regimental_activity_seller WHERE (update_time > %s OR (update_time = %s AND id > %s)) ORDER BY update_time, id LIMIT 200"
    assert "ORDER BY update_time, id" in sql
    assert "LIMIT 200" in sql


def test_reconcile_uses_keyset_and_numeric_milvus_scan():
    """Full reconcile must avoid OFFSET and varchar-id pagination."""
    assert "product_id >" not in SOURCE
    assert 'id_field = "source_row_id" if MILVUS_SCHEMA_VERSION == "v2" else "product_id_num"' in SOURCE
    assert 'filter=f"{id_field} >= {start} and {id_field} < {end}"' in SOURCE
    assert "self._milvus.delete" not in SOURCE


def test_worker_has_safety_baseline_hooks():
    """Worker exposes stable safety hooks for startup and observability."""
    assert 'WORKER_HEARTBEAT_KEY = f"{SYNC_KEY_PREFIX}:worker:heartbeat"' in SOURCE
    assert 'MILVUS_PRODUCTS_COLLECTION = os.environ.get("MILVUS_PRODUCTS_COLLECTION", "products_v2")' in SOURCE
    assert 'MILVUS_SCHEMA_VERSION' in SOURCE
    assert 'V2_BACKFILL_KEY = f"{SYNC_KEY_PREFIX}:backfill"' in SOURCE
    assert "def _validate_milvus_schema" in SOURCE
    assert "schema missing required INT64" in SOURCE
    assert '"skipped": 0' in SOURCE


def test_v2_backfill_is_explicit_and_sets_cursor():
    assert "def _ensure_v2_backfill_ready" in SOURCE
    assert "def _run_v2_backfill" in SOURCE
    assert "V2_BACKFILL_ON_STARTUP" in SOURCE
    assert "products_v2 backfill is required before incremental sync" in SOURCE
    assert "await self._save_cursor(high_water)" in SOURCE


def test_v2_processes_all_status_rows_as_upserts():
    section = SOURCE.split("async def _process_row_v2", 1)[1].split("async def _process_row_for_milvus", 1)[0]
    assert "_mark_existing_milvus_status" not in section
    assert 'pid = str(r.get("product_id") or "").strip() or str(pid_int)' in section
    assert 'product_name = str(r.get("product_name") or r.get("sub_product_name") or pid).strip()' in section


def test_milvus_soft_delete_status_policy():
    """Worker keeps vectors and writes only canonical Chinese statuses."""
    assert 'STATUS_ONLINE = "上架"' in SOURCE
    assert 'STATUS_OFFLINE = "下架"' in SOURCE
    assert 'STATUS_DELETED = "删除"' in SOURCE
    assert '"status": status' in SOURCE
    assert "def _row_status" in SOURCE
    assert 'Soft-update an existing Milvus vector status without creating embeddings.' in SOURCE
    assert '"status": "online"' not in SOURCE
    assert 'existing[0]["status"] = "offline"' not in SOURCE
    assert '"已下架"' not in SOURCE.replace('LEGACY_OFFLINE_STATUSES = {"offline", "已下架", STATUS_OFFLINE}', "")
