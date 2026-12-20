"""Tests for daily report router helpers."""
import json
import os
import sys
import types

import pytest
from fastapi import HTTPException

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_serialize_category_product():
    from routers.daily_report import _serialize_category_product

    row = {
        "id": 123,
        "product_name": "product-a",
        "category_name": "category-a",
        "product_img": "https://example.com/a.png",
        "shop_name": "shop-a",
        "dsr": "89",
        "sales": 1000,
        "price": "19.90",
        "commission": "26.7",
    }

    result = _serialize_category_product(row, {"data_source": "local"})

    assert result["id"] == 123
    assert result["name"] == "product-a"
    assert result["category"] == "category-a"
    assert result["dsr"] == 89
    assert result["price"] == 19.9
    assert result["commission"] == 26.7
    assert result["data_source"] == "local"


@pytest.mark.asyncio
async def test_daily_report_category_products_invalid_sort():
    from routers.daily_report import daily_report_category_products

    with pytest.raises(HTTPException) as exc:
        await daily_report_category_products("2026-06-21", "category-a", sort="bad", limit=10)
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_daily_report_category_products_reads_snapshot(monkeypatch):
    from routers import daily_report

    snapshot = {
        "version": 1,
        "categories": {
            "category-a": {
                "sales": [],
                "commission": [
                    {
                        "id": 123,
                        "name": "item-a",
                        "category": "category-a",
                        "sales": 1000,
                        "commission": 26.7,
                    },
                    {
                        "id": 456,
                        "name": "item-b",
                        "category": "category-a",
                        "sales": 900,
                        "commission": 22.1,
                    },
                ],
            }
        },
    }

    class FakePool:
        async def query(self, sql, params=None):
            assert "DailyReport" in sql
            assert params == ("2026-06-21",)
            return [{"categoryProducts": json.dumps(snapshot)}]

    async def get_fake_pool():
        return FakePool()

    monkeypatch.setitem(
        sys.modules,
        "lib.agent_pool",
        types.SimpleNamespace(get_agent_pool=get_fake_pool),
    )

    result = await daily_report.daily_report_category_products(
        "2026-06-21", "category-a", sort="commission", limit=1
    )

    assert result["category"] == "category-a"
    assert result["sort"] == "commission"
    assert result["snapshot_available"] is True
    assert result["products"] == [
        {
            "id": 123,
            "name": "item-a",
            "category": "category-a",
            "sales": 1000,
            "commission": 26.7,
        }
    ]


@pytest.mark.asyncio
async def test_daily_report_category_products_query_handles_slash_category(monkeypatch):
    from routers import daily_report

    category = "tableware>cutlery>spoon/fork"
    snapshot = {
        "version": 1,
        "categories": {
            category: {
                "sales": [
                    {
                        "id": 789,
                        "name": "item-with-slash-category",
                        "category": category,
                        "sales": 321,
                    }
                ],
                "commission": [],
            }
        },
    }

    class FakePool:
        async def query(self, sql, params=None):
            assert "DailyReport" in sql
            assert params == ("2026-06-21",)
            return [{"categoryProducts": json.dumps(snapshot)}]

    async def get_fake_pool():
        return FakePool()

    monkeypatch.setitem(
        sys.modules,
        "lib.agent_pool",
        types.SimpleNamespace(get_agent_pool=get_fake_pool),
    )

    result = await daily_report.daily_report_category_products_by_query(
        "2026-06-21", category=category, sort="sales", limit=10
    )

    assert result["category"] == category
    assert result["snapshot_available"] is True
    assert result["products"] == [
        {
            "id": 789,
            "name": "item-with-slash-category",
            "category": category,
            "sales": 321,
        }
    ]


@pytest.mark.asyncio
async def test_daily_report_category_products_without_snapshot(monkeypatch):
    from routers import daily_report

    class FakePool:
        async def query(self, sql, params=None):
            return [{"categoryProducts": None}]

    async def get_fake_pool():
        return FakePool()

    monkeypatch.setitem(
        sys.modules,
        "lib.agent_pool",
        types.SimpleNamespace(get_agent_pool=get_fake_pool),
    )

    result = await daily_report.daily_report_category_products(
        "2026-06-21", "category-a", sort="sales", limit=10
    )

    assert result["snapshot_available"] is False
    assert result["products"] == []


@pytest.mark.asyncio
async def test_daily_report_generate_returns_500_on_failure(monkeypatch):
    from routers import daily_report

    async def fail_generate():
        return False

    monkeypatch.setattr(daily_report, "generate_daily_report", fail_generate)

    with pytest.raises(HTTPException) as exc:
        await daily_report.daily_report_generate()

    assert exc.value.status_code == 500


@pytest.mark.asyncio
async def test_daily_report_generate_returns_generated_on_success(monkeypatch):
    from routers import daily_report

    async def ok_generate():
        return True

    monkeypatch.setattr(daily_report, "generate_daily_report", ok_generate)

    assert await daily_report.daily_report_generate() == {"status": "generated"}
