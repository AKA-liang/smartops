"""Tests for trends router API helpers."""
import os
import sys
import types
import importlib

import pytest
from fastapi import HTTPException

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class FakeProductReadUnavailable(Exception):
    pass


def load_trends(monkeypatch):
    sys.modules.pop("routers.trends", None)
    monkeypatch.setitem(
        sys.modules,
        "lib.agent_pool",
        types.SimpleNamespace(get_agent_pool=lambda: None),
    )
    monkeypatch.setitem(
        sys.modules,
        "lib.product_read_repo",
        types.SimpleNamespace(
            ProductReadUnavailable=FakeProductReadUnavailable,
            get_product_read_repo=lambda: None,
        ),
    )
    return importlib.import_module("routers.trends")


@pytest.mark.asyncio
async def test_trends_categories_returns_summary_fields(monkeypatch):
    trends = load_trends(monkeypatch)

    class FakePool:
        async def query(self, sql, params=None):
            assert "TrendSnapshot" in sql
            assert params == (7,)
            return [{
                "category": "food",
                "growth": 12,
                "product_count": 345,
                "avg_price": "26.78",
                "avg_commission": "19.25",
                "avg_sales": "103936",
                "total_sales": 987654,
            }]

    async def get_fake_pool():
        return FakePool()

    monkeypatch.setattr(trends, "get_agent_pool", get_fake_pool)

    result = await trends.trends_categories("7d")

    assert result == [{
        "category": "food",
        "growth": 12,
        "product_count": 345,
        "avg_price": 26.78,
        "avg_commission": 19.25,
        "avg_sales": 103936.0,
        "total_sales": 987654,
    }]


@pytest.mark.asyncio
async def test_trends_categories_invalid_period(monkeypatch):
    trends = load_trends(monkeypatch)

    with pytest.raises(HTTPException) as exc:
        await trends.trends_categories("90d")

    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_trends_category_products_query_handles_slash_category(monkeypatch):
    trends = load_trends(monkeypatch)

    category = "tableware>cutlery>spoon/fork"

    class FakeResult:
        rows = [{
            "source_row_id": 123,
            "product_id": "3827233733447122994",
            "product_name": "slash category product",
            "category_name": category,
            "sales": 456,
            "price": "19.9",
            "commission": "26.7",
        }]

        def metadata(self):
            return {"data_source": "fake"}

    class FakeRepo:
        async def query(self, sql, params=None):
            assert "category_name = %s" in sql
            assert params == (category,)
            return FakeResult()

    monkeypatch.setattr(trends, "get_product_read_repo", lambda: FakeRepo())

    result = await trends.trends_category_products_by_query(category=category)

    assert result == [{
        "id": "3827233733447122994",
        "productId": "3827233733447122994",
        "source_row_id": 123,
        "name": "slash category product",
        "category": category,
        "sales": 456,
        "price": 19.9,
        "commission": 26.7,
        "data_source": "fake",
    }]


@pytest.mark.asyncio
async def test_trends_hot_invalid_type(monkeypatch):
    trends = load_trends(monkeypatch)

    with pytest.raises(HTTPException) as exc:
        await trends.trends_hot(type="bad")

    assert exc.value.status_code == 400
