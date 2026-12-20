"""Tests for trend collection cache versioning and locking."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


from lib import trend_collector


class FakeRedis:
    def __init__(self, locked=False):
        self.store = {}
        self.locked = locked
        self.deleted = []

    async def set(self, key, value, ex=None, nx=False):
        if nx and self.locked:
            return None
        self.store[key] = value
        return True

    async def get(self, key):
        return self.store.get(key)

    async def delete(self, *keys):
        self.deleted.extend(keys)
        for key in keys:
            self.store.pop(key, None)


class FakeResult:
    def __init__(self, rows=None, error=None):
        self.rows = rows or []
        self.error = error

class FakeRepo:
    def __init__(self, result):
        self._result = result

    async def query(self, sql, params=None):
        if self._result.error:
            raise self._result.error
        assert "FROM regimental_activity_seller" in sql
        return self._result


class FakeAgentPool:
    def __init__(self):
        self.params = None

    async def executemany(self, sql, params):
        self.params = params


@pytest.mark.asyncio
async def test_collect_snapshot_success_updates_version():
    redis = FakeRedis()
    agent_pool = FakeAgentPool()
    rows = [{
        "category_name": "食品饮料",
        "product_count": 100,
        "avg_price": 19.9,
        "avg_commission": 22.5,
        "avg_sales_30d": 3000,
        "total_sales_30d": 90000,
        "new_products_1h": 4,
    }]

    def get_product_read_repo():
        return FakeRepo(FakeResult(rows=rows))

    async def get_agent_pool():
        return agent_pool

    result = await trend_collector._collect_snapshot_unlocked(redis, get_product_read_repo, get_agent_pool)

    assert result == {"status": "collected", "categories": 1}
    assert trend_collector.TREND_CACHE_VERSION_KEY in redis.store
    assert trend_collector.TREND_CACHE_LAST_SUCCESS_KEY in redis.store
    assert trend_collector.TREND_CACHE_LAST_ERROR_KEY in redis.deleted
    assert agent_pool.params[0][0] == "食品饮料"


@pytest.mark.asyncio
async def test_collect_snapshot_failure_records_error_without_version():
    redis = FakeRedis()

    def get_product_read_repo():
        return FakeRepo(FakeResult(error=RuntimeError("db down")))

    async def get_agent_pool():
        raise AssertionError("agent pool should not be used")

    result = await trend_collector._collect_snapshot_unlocked(redis, get_product_read_repo, get_agent_pool)

    assert result["status"] == "failed"
    assert trend_collector.TREND_CACHE_VERSION_KEY not in redis.store
    assert trend_collector.TREND_CACHE_LAST_ERROR_KEY in redis.store


@pytest.mark.asyncio
async def test_redis_lock_blocks_concurrent_collection():
    redis = FakeRedis(locked=True)

    assert await trend_collector._acquire_redis_lock(redis) is False


def test_collect_interval_defaults_to_three_hours(monkeypatch):
    monkeypatch.delenv("TREND_COLLECT_INTERVAL_SECONDS", raising=False)

    assert trend_collector._get_collect_interval_seconds() == 10800
