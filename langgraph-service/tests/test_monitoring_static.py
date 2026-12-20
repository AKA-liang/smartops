"""Static guardrails for SmartOps monitoring integration."""
from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_prometheus_compose_service_exists():
    compose = ROOT.joinpath("docker-compose.yml").read_text(encoding="utf-8")
    assert "prometheus:" in compose
    assert "prom/prometheus" in compose
    assert "9090:9090" in compose
    assert "PROMETHEUS_URL=http://prometheus:9090" in compose


def test_prometheus_scrapes_langgraph_metrics():
    config = ROOT.joinpath("monitoring", "prometheus.yml").read_text(encoding="utf-8")
    assert "metrics_path: /metrics" in config
    assert "langgraph:8000" in config
    assert "/etc/prometheus/rules/*.yml" in config


def test_sync_alert_rules_cover_core_failures():
    rules = ROOT.joinpath("monitoring", "rules", "smartops-sync.yml").read_text(encoding="utf-8")
    for alert_name in [
        "SmartOpsSyncCursorLagHigh",
        "SmartOpsSyncWorkerHeartbeatStale",
        "SmartOpsSyncCloudGapHigh",
        "SmartOpsSyncSourceGapHigh",
        "SmartOpsMilvusPhysicalBloatHigh",
        "SmartOpsMilvusCompactionFailed",
        "SmartOpsSyncErrorsObserved",
    ]:
        assert alert_name in rules


def test_admin_alerts_api_is_admin_only_and_uses_prometheus():
    route = ROOT.joinpath("agent-app", "src", "app", "api", "admin", "alerts", "route.ts").read_text(encoding="utf-8")
    assert "x-user-role" in route
    assert "superadmin" in route
    assert "/api/v1/alerts" in route
    assert "Prometheus unavailable" in route
