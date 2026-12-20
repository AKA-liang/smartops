"""Tests for platform product ID resolution."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    @property
    def first(self):
        return self.rows[0] if self.rows else None


class FakeRepo:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def query(self, sql, params=None):
        self.calls.append((sql, params))
        return FakeResult(self.responses.pop(0))

    async def query_one(self, sql, params=None):
        self.calls.append((sql, params))
        return FakeResult(self.responses.pop(0))


@pytest.mark.asyncio
async def test_resolver_prefers_platform_id_and_reports_duplicates(monkeypatch):
    from lib import product_identity

    repo = FakeRepo([
        [{"cnt": 3}],
        [{"id": 42, "product_id": "3827233733447122994", "deleted": 0, "product_online": 1}],
    ])
    monkeypatch.setattr(product_identity, "get_product_read_repo", lambda: repo)

    identity = await product_identity.resolve_product_identity("3827233733447122994", require_online=True)

    assert identity.product_id == "3827233733447122994"
    assert identity.source_row_id == 42
    assert identity.id_type == "platform_product_id"
    assert identity.ambiguous_count == 3
    assert "ORDER BY deleted ASC, product_online DESC, update_time DESC, id DESC" in repo.calls[1][0]


@pytest.mark.asyncio
async def test_resolver_falls_back_to_legacy_source_row_id(monkeypatch):
    from lib import product_identity

    repo = FakeRepo([
        [{"cnt": 0}],
        [{"id": 123, "product_id": "999999999999", "deleted": 0, "product_online": 1}],
    ])
    monkeypatch.setattr(product_identity, "get_product_read_repo", lambda: repo)

    identity = await product_identity.resolve_product_identity("123")

    assert identity.product_id == "999999999999"
    assert identity.source_row_id == 123
    assert identity.id_type == "legacy_source_row_id"


@pytest.mark.asyncio
async def test_source_row_resolver_uses_exact_row(monkeypatch):
    from lib import product_identity

    repo = FakeRepo([
        [{"id": 123, "product_id": "3827233733447122994", "deleted": 0, "product_online": 0}],
    ])
    monkeypatch.setattr(product_identity, "get_product_read_repo", lambda: repo)

    identity = await product_identity.resolve_source_row_identity("123")

    assert identity.product_id == "3827233733447122994"
    assert identity.source_row_id == 123
    assert identity.id_type == "source_row_id"
    assert identity.status == "offline"
    assert "WHERE id = %s" in repo.calls[0][0]


@pytest.mark.asyncio
async def test_resolver_rejects_offline_when_required(monkeypatch):
    from lib import product_identity

    repo = FakeRepo([
        [{"cnt": 1}],
        [{"id": 42, "product_id": "3827233733447122994", "deleted": 0, "product_online": 0}],
    ])
    monkeypatch.setattr(product_identity, "get_product_read_repo", lambda: repo)

    with pytest.raises(product_identity.ProductIdentityError) as exc:
        await product_identity.resolve_product_identity("3827233733447122994", require_online=True)

    assert exc.value.code == "product_offline"
    assert exc.value.status_code == 404


def test_resolver_rejects_invalid_id():
    from lib.product_identity import ProductIdentityError, normalize_product_id

    with pytest.raises(ProductIdentityError) as exc:
        normalize_product_id("abc")

    assert exc.value.code == "invalid_product_id"
    assert exc.value.status_code == 400


def test_product_identity_resolver_class_is_exposed():
    from lib.product_identity import ProductIdentityResolver, get_product_identity_resolver

    assert isinstance(get_product_identity_resolver(), ProductIdentityResolver)
