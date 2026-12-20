"""Static guardrails for product sync admin dashboard behavior."""
from pathlib import Path


SOURCE = Path(__file__).parents[1].joinpath("routers", "admin.py").read_text(encoding="utf-8")


def test_dashboard_uses_total_cloud_count_for_sync_gap():
    assert 'output_fields=["count(*)"]' not in SOURCE
    assert "async def _milvus_counts" in SOURCE
    assert "asyncio.to_thread(read_collection_stats)" in SOURCE
    assert '"count_approximate": True' in SOURCE
    assert '"sync_worker_hint"' in SOURCE
    assert '"physical_row_count"' in SOURCE
    assert '"milvus_active"' in SOURCE
    assert '"milvus_logical"' in SOURCE
    assert '"gap": source_total - milvus_active' in SOURCE
    assert '"cloud_gap": source_total - milvus_active' in SOURCE
    assert '"cloud_status_counts"' in SOURCE
    assert "get_local_product_pool" not in SOURCE


def test_dashboard_cursor_and_reconcile_fallbacks_exist():
    assert "SELECT cursor_ts, cursor_id, updated_at FROM sync_cursor WHERE id = 1" in SOURCE
    assert "INSERT INTO sync_cursor" in SOURCE
    assert "latest_reconcile_report" in SOURCE
    assert "reconcile_lock" in SOURCE


def test_prometheus_metrics_endpoint_exposes_required_metrics():
    assert '@router.get("/metrics")' in SOURCE
    for metric in [
        "smartops_sync_cursor_lag_seconds",
        "smartops_sync_cloud_gap",
        "smartops_sync_source_gap",
        "smartops_milvus_active_count",
        "smartops_milvus_logical_count",
        "smartops_milvus_physical_row_count",
        "smartops_milvus_storage_bloat_ratio",
        "smartops_milvus_compaction_last_error",
        "smartops_sync_worker_heartbeat_age_seconds",
        "smartops_sync_reconcile_last_success_timestamp",
        "smartops_sync_reconcile_lock_ttl_seconds",
        "smartops_sync_errors_total",
    ]:
        assert metric in SOURCE
