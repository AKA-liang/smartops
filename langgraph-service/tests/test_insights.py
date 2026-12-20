"""Tests for insights router helpers and SQL construction."""
import os
import sys
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.mark.parametrize("period,days", [("7d", 7), ("30d", 30), ("90d", 90)])
def test_rolling_period_bounds(period, days):
    from routers.insights import _period_bounds

    start, end = _period_bounds(period)
    assert end - start == timedelta(days=days)


def test_calendar_periods_use_shanghai_midnight():
    from routers import insights

    now = datetime(2026, 1, 1, 0, 15, tzinfo=insights.SH_TZ)
    midnight = datetime(2026, 1, 1)
    with patch.object(insights, "datetime") as clock:
        clock.now.return_value = now
        assert insights._period_bounds("today") == (midnight, datetime(2026, 1, 1, 0, 15))
        assert insights._period_bounds("yesterday") == (datetime(2025, 12, 31), midnight)
        clock.now.assert_called_with(insights.SH_TZ)


def test_invalid_period_returns_bad_request():
    from routers.insights import _period_bounds
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        _period_bounds("invalid")
    assert exc.value.status_code == 400


def test_parse_statuses_all():
    from routers.insights import _parse_statuses

    assert _parse_statuses("all") is None
    assert _parse_statuses("") is None


def test_parse_statuses_valid():
    from routers.insights import _parse_statuses

    assert _parse_statuses("2,3") == [2, 3]
    assert _parse_statuses("2, 3") == [2, 3]


def test_parse_statuses_unknown_code():
    from routers.insights import _parse_statuses

    result = _parse_statuses("99")
    assert result is None


@pytest.mark.asyncio
async def test_get_order_tables_filters_by_candidates():
    from routers.insights import _get_order_tables
    from datetime import date

    pool = AsyncMock()
    pool.query = AsyncMock(return_value=[
        {"TABLE_NAME": "buyin_colonel_order_202606"},
        {"TABLE_NAME": "buyin_colonel_order_202605"},
        {"TABLE_NAME": "buyin_colonel_order_202512"},
        {"TABLE_NAME": "buyin_colonel_order_other"},
    ])

    tables = await _get_order_tables(pool, date(2026, 6, 1), date(2026, 6, 30))
    assert "buyin_colonel_order_202606" in tables
    assert "buyin_colonel_order_202605" not in tables  # different month
    assert "buyin_colonel_order_202512" not in tables
    assert "buyin_colonel_order_other" not in tables  # no match pattern


@pytest.mark.asyncio
async def test_get_order_tables_cross_month():
    from routers.insights import _get_order_tables
    from datetime import date

    pool = AsyncMock()
    pool.query = AsyncMock(return_value=[
        {"TABLE_NAME": "buyin_colonel_order_202606"},
        {"TABLE_NAME": "buyin_colonel_order_202605"},
        {"TABLE_NAME": "buyin_colonel_order_202604"},
    ])

    tables = await _get_order_tables(pool, date(2026, 5, 15), date(2026, 6, 15))
    assert len(tables) == 2
    assert "buyin_colonel_order_202605" in tables
    assert "buyin_colonel_order_202606" in tables


def test_money_or_none():
    from routers.insights import _money_or_none

    assert _money_or_none(None) is None
    assert _money_or_none(0) == 0.0
    assert _money_or_none("2500.00") == 2500.00


def test_serialize_sales_row():
    from routers.insights import _serialize_sales_row

    row = {
        "category_name": "智能家居",
        "pay_items": 100,
        "refund_items": 20,
        "net_items": 80,
        "pay_amount": 1234.56,
        "refund_amount": 200.00,
        "daren_count": 5,
    }
    result = _serialize_sales_row(row)
    assert result["category_name"] == "智能家居"
    assert result["net_items"] == 80
    assert result["pay_items"] == 100
    assert result["refund_items"] == 20
    assert result["daren_count"] == 5


def test_serialize_sales_row_nulls():
    from routers.insights import _serialize_sales_row

    row = {
        "category_name": None,
        "pay_items": None,
        "refund_items": None,
        "net_items": None,
        "pay_amount": None,
        "refund_amount": None,
        "daren_count": None,
    }
    result = _serialize_sales_row(row)
    assert result["category_name"] == ""
    assert result["net_items"] == 0
    assert result["pay_items"] == 0


def test_build_sales_union():
    from routers.insights import _build_sales_union
    from datetime import datetime

    tables = [
        "buyin_colonel_order_202606",
        "buyin_colonel_order_202605",
    ]
    start = datetime(2026, 6, 1)
    end = datetime(2026, 6, 12)

    sql, params = _build_sales_union(tables, start, end)

    assert "UNION ALL" in sql
    assert "buyin_colonel_order_202606" in sql
    assert "buyin_colonel_order_202605" in sql
    assert "flow_point IN ('PAY_SUCC', 'REFUND')" in sql
    assert len(params) == 4  # 2 tables * 2 params each


def test_sample_status_map_complete():
    from routers.insights import SAMPLE_STATUS_MAP

    assert SAMPLE_STATUS_MAP[1] == "待审核"
    assert SAMPLE_STATUS_MAP[2] == "待发货"
    assert SAMPLE_STATUS_MAP[3] == "已发货"
    assert SAMPLE_STATUS_MAP[5] == "已关闭"
