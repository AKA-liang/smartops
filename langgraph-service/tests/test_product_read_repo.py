"""Tests for cloud-only product reads."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_product_read_result_metadata_is_cloud_source_only():
    from lib.product_read_repo import ProductReadResult

    result = ProductReadResult(rows=[{"id": 1}], source="cloud")

    assert result.first == {"id": 1}
    assert result.metadata() == {"data_source": "cloud"}


def test_product_read_unavailable_is_runtime_error():
    from lib.product_read_repo import ProductReadUnavailable

    assert issubclass(ProductReadUnavailable, RuntimeError)


@pytest.mark.asyncio
async def test_product_read_repo_queries_readonly_pool(monkeypatch):
    from lib import product_read_repo

    class FakePool:
        async def query(self, sql, params=None):
            assert sql == "SELECT * FROM regimental_activity_seller WHERE id=%s"
            assert params == (123,)
            return [{"id": 123}]

    async def fake_pool():
        return FakePool()

    monkeypatch.setattr(product_read_repo, "get_readonly_pool", fake_pool)

    result = await product_read_repo.ProductReadRepo().query(
        "SELECT * FROM regimental_activity_seller WHERE id=%s",
        (123,),
    )

    assert result.rows == [{"id": 123}]
    assert result.source == "cloud"


@pytest.mark.asyncio
async def test_product_read_repo_wraps_cloud_errors(monkeypatch):
    from lib import product_read_repo

    class FakePool:
        async def query(self, sql, params=None):
            raise RuntimeError("db down")

    async def fake_pool():
        return FakePool()

    monkeypatch.setattr(product_read_repo, "get_readonly_pool", fake_pool)

    with pytest.raises(product_read_repo.ProductReadUnavailable) as exc:
        await product_read_repo.ProductReadRepo().query("SELECT 1")

    assert "cloud product db unavailable" in str(exc.value)
