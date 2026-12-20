"""Tests for Redis caching around the admin dashboard."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


from routers import admin


class FakeRedis:
    def __init__(self):
        self.store = {}
        self.expiries = {}
        self.deleted = []

    async def get(self, key):
        return self.store.get(key)

    async def set(self, key, value, ex=None):
        self.store[key] = value
        self.expiries[key] = ex

    async def delete(self, *keys):
        self.deleted.extend(keys)
        for key in keys:
            self.store.pop(key, None)


@pytest.mark.asyncio
async def test_dashboard_uses_redis_cache(monkeypatch):
    redis = FakeRedis()
    calls = 0

    async def build_dashboard():
        nonlocal calls
        calls += 1
        return {"timestamp": calls, "sync_worker": {"status": "ok"}}

    monkeypatch.setattr(admin, "get_redis", lambda: redis)
    monkeypatch.setattr(admin, "_build_dashboard", build_dashboard)

    first = await admin.get_dashboard()
    second = await admin.get_dashboard()

    assert first == {"timestamp": 1, "sync_worker": {"status": "ok"}}
    assert second == first
    assert calls == 1
    assert redis.expiries[admin.DASHBOARD_CACHE_KEY] == 600


@pytest.mark.asyncio
async def test_dashboard_falls_back_when_redis_missing(monkeypatch):
    async def build_dashboard():
        return {"timestamp": 2}

    monkeypatch.setattr(admin, "get_redis", lambda: None)
    monkeypatch.setattr(admin, "_build_dashboard", build_dashboard)

    assert await admin.get_dashboard() == {"timestamp": 2}


@pytest.mark.asyncio
async def test_trigger_reconcile_clears_dashboard_cache(monkeypatch):
    redis = FakeRedis()

    async def reconcile_status():
        return {"in_progress": False}

    monkeypatch.setattr(admin, "get_redis", lambda: redis)
    monkeypatch.setattr(admin, "reconcile_status", reconcile_status)

    result = await admin.trigger_reconcile()

    assert result["status"] == "triggered"
    assert admin.RECONCILE_KEY in redis.deleted
    assert admin.DASHBOARD_CACHE_KEY in redis.deleted
