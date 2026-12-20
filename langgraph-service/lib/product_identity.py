from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

from lib.product_read_repo import ProductReadUnavailable, get_product_read_repo


class ProductIdentityError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int = 404):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class ProductIdentity:
    product_id: str
    source_row_id: int
    id_type: str
    ambiguous_count: int = 1
    resolved_at: str = ""
    deleted: bool = False
    product_online: bool = False
    status: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "source_row_id": self.source_row_id,
            "id_type": self.id_type,
            "ambiguous_count": self.ambiguous_count,
            "resolved_at": self.resolved_at,
            "deleted": self.deleted,
            "product_online": self.product_online,
            "status": self.status,
        }


def normalize_product_id(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        raise ProductIdentityError("invalid_product_id", "product id is required", 400)
    if not text.isdigit():
        raise ProductIdentityError("invalid_product_id", "product id must be numeric", 400)
    return text


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def product_status_from_row(row: dict[str, Any]) -> str:
    if int(row.get("deleted") or 0) == 1:
        return "deleted"
    if int(row.get("product_online") or 0) == 1:
        return "online"
    return "offline"


def _identity_from_row(
    row: dict[str, Any],
    *,
    input_id: str,
    id_type: str,
    ambiguous_count: int = 1,
) -> ProductIdentity:
    return ProductIdentity(
        product_id=str(row.get("product_id") or input_id),
        source_row_id=int(row["id"]),
        id_type=id_type,
        ambiguous_count=ambiguous_count,
        resolved_at=_now_iso(),
        deleted=int(row.get("deleted") or 0) == 1,
        product_online=int(row.get("product_online") or 0) == 1,
        status=product_status_from_row(row),
    )


def _enforce_visibility(row: dict[str, Any], *, require_online: bool):
    if not require_online:
        return
    if int(row.get("deleted") or 0) == 1:
        raise ProductIdentityError("product_deleted", "product is deleted", 404)
    if int(row.get("product_online") or 0) != 1:
        raise ProductIdentityError("product_offline", "product is offline", 404)


async def resolve_product_identity(value: Any, *, require_online: bool = False) -> ProductIdentity:
    """Resolve employee-facing platform product_id to the current source row.

    Resolution intentionally prefers platform product_id over legacy internal row id.
    """
    product_id = normalize_product_id(value)
    repo = get_product_read_repo()
    try:
        count_result = await repo.query(
            "SELECT COUNT(*) AS cnt FROM regimental_activity_seller WHERE product_id = %s",
            (product_id,),
        )
        ambiguous_count = int((count_result.first or {}).get("cnt") or 0)
        if ambiguous_count:
            rows_result = await repo.query(
                """
                SELECT id, product_id, deleted, product_online
                FROM regimental_activity_seller
                WHERE product_id = %s
                ORDER BY deleted ASC, product_online DESC, update_time DESC, id DESC
                LIMIT 1
                """,
                (product_id,),
            )
            row = rows_result.first
            if not row:
                raise ProductIdentityError("product_not_found", "product id was not found", 404)
            _enforce_visibility(row, require_online=require_online)
            return _identity_from_row(
                row,
                input_id=product_id,
                id_type="platform_product_id",
                ambiguous_count=ambiguous_count,
            )

        legacy_result = await repo.query_one(
            """
            SELECT id, product_id, deleted, product_online
            FROM regimental_activity_seller
            WHERE id = %s
            LIMIT 1
            """,
            (int(product_id),),
        )
    except ProductIdentityError:
        raise
    except ProductReadUnavailable:
        raise
    except Exception as e:
        raise ProductIdentityError("product_lookup_failed", str(e)[:160], 503) from e

    row = legacy_result.first
    if not row:
        raise ProductIdentityError("product_not_found", "product id was not found", 404)
    _enforce_visibility(row, require_online=require_online)
    return _identity_from_row(
        row,
        input_id=product_id,
        id_type="legacy_source_row_id",
        ambiguous_count=1,
    )


async def resolve_source_row_identity(value: Any, *, require_online: bool = False) -> ProductIdentity:
    source_row_id = normalize_product_id(value)
    repo = get_product_read_repo()
    try:
        result = await repo.query_one(
            """
            SELECT id, product_id, deleted, product_online
            FROM regimental_activity_seller
            WHERE id = %s
            LIMIT 1
            """,
            (int(source_row_id),),
        )
    except ProductReadUnavailable:
        raise
    except Exception as e:
        raise ProductIdentityError("product_lookup_failed", str(e)[:160], 503) from e

    row = result.first
    if not row:
        raise ProductIdentityError("product_not_found", "source row id was not found", 404)
    _enforce_visibility(row, require_online=require_online)
    return _identity_from_row(
        row,
        input_id=source_row_id,
        id_type="source_row_id",
        ambiguous_count=1,
    )


async def resolve_product_identities(
    values: Iterable[Any], *, require_online: bool = False
) -> list[ProductIdentity]:
    identities: list[ProductIdentity] = []
    seen: set[int] = set()
    for value in values:
        identity = await resolve_product_identity(value, require_online=require_online)
        if identity.source_row_id in seen:
            continue
        seen.add(identity.source_row_id)
        identities.append(identity)
    return identities


async def resolve_source_row_identities(
    values: Iterable[Any], *, require_online: bool = False
) -> list[ProductIdentity]:
    identities: list[ProductIdentity] = []
    seen: set[int] = set()
    for value in values:
        identity = await resolve_source_row_identity(value, require_online=require_online)
        if identity.source_row_id in seen:
            continue
        seen.add(identity.source_row_id)
        identities.append(identity)
    return identities


class ProductIdentityResolver:
    async def resolve(self, value: Any, *, require_online: bool = False) -> ProductIdentity:
        return await resolve_product_identity(value, require_online=require_online)

    async def resolve_many(
        self, values: Iterable[Any], *, require_online: bool = False
    ) -> list[ProductIdentity]:
        return await resolve_product_identities(values, require_online=require_online)

    async def resolve_source_row(self, value: Any, *, require_online: bool = False) -> ProductIdentity:
        return await resolve_source_row_identity(value, require_online=require_online)

    async def resolve_source_rows(
        self, values: Iterable[Any], *, require_online: bool = False
    ) -> list[ProductIdentity]:
        return await resolve_source_row_identities(values, require_online=require_online)


_resolver = ProductIdentityResolver()


def get_product_identity_resolver() -> ProductIdentityResolver:
    return _resolver


def identity_error_payload(error: ProductIdentityError) -> dict[str, Any]:
    return {"error": error.code, "message": str(error)}
