"""Tests for daily report insight helpers."""
import os
import sys
import types
import inspect

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_generate_daily_report_sql_writes_snapshot_and_numeric_commission_sort():
    from lib import report_generator

    source = inspect.getsource(report_generator.generate_daily_report)

    assert "categoryProducts" in source
    assert "generatedAt=NOW()" in source
    assert "CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2)) DESC, sales DESC" in source


def test_build_rule_daily_report_with_previous_data():
    from lib.report_generator import build_rule_daily_report

    report = {
        "new_products": 120,
        "total_online": 1000,
        "avg_commission": 18.5,
        "top_sales": [
            {"id": 1, "name": "爆款杯子", "sales": 3000, "category": "餐饮具"},
            {"id": 3, "name": "新晋餐盘", "sales": 900, "category": "餐饮具"},
            {"id": 4, "name": "保温壶", "sales": 800, "category": "水具"},
            {"id": 2, "name": "掉速碗", "sales": 700, "category": "餐饮具"},
        ],
        "top_commission": [
            {"id": 8, "name": "高佣玻璃杯", "sales": 100, "commission": 32, "category": "水具"},
        ],
    }
    previous = {
        "new_products": 80,
        "total_online": 900,
        "avg_commission": 16.0,
        "top_sales": [
            {"id": 2, "name": "掉速碗", "sales": 1200},
            {"id": 9, "name": "昨日榜首", "sales": 1100},
            {"id": 1, "name": "爆款杯子", "sales": 1000},
        ],
        "top_commission": [
            {"id": 8, "name": "高佣玻璃杯", "sales": 100, "commission": 25},
        ],
    }
    categories = [
        {
            "categoryName": "餐饮具",
            "productCount": 600,
            "avgPrice": 18.8,
            "avgCommission": 25.5,
            "avgSales30d": 240,
            "newProducts1h": 8,
        }
    ]

    result = build_rule_daily_report(report, previous, categories)

    assert result["insight_summary"]["riskLevel"] == "high"
    assert result["action_items"][0]["type"] == "category_opportunity"
    assert result["category_growth"][0]["tags"] == ["高佣", "上新快", "销量强"]
    assert any(a["type"] == "排名骤降" for a in result["anomalies"])
    assert any(a["type"] == "佣金异动" for a in result["anomalies"])


def test_build_rule_daily_report_handles_empty_lists():
    from lib.report_generator import build_rule_daily_report

    result = build_rule_daily_report(
        {"new_products": 0, "total_online": 0, "avg_commission": 0, "top_sales": [], "top_commission": []},
        None,
        [],
    )

    assert result["insight_summary"]["riskLevel"] == "low"
    assert result["action_items"] == []
    assert result["anomalies"] == []
    assert "新增 0" in result["insight_summary"]["headline"]


@pytest.mark.asyncio
async def test_polish_insight_summary_falls_back_without_llm(monkeypatch):
    from lib import report_generator

    rule = {
        "headline": "规则标题",
        "summary": "规则摘要",
        "bullets": ["规则事实"],
        "riskLevel": "low",
    }

    async def broken_stream(*args, **kwargs):
        raise RuntimeError("no llm")
        yield  # pragma: no cover

    class BrokenClient:
        def chat_stream(self, *args, **kwargs):
            return broken_stream()

    monkeypatch.setitem(sys.modules, "lib.llm_client", types.SimpleNamespace(LLMClient=BrokenClient))

    result = await report_generator.polish_insight_summary(rule, [])

    assert result == rule
