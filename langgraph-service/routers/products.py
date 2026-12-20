import json
import os
from typing import Any

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from lib.product_identity import (
    ProductIdentity,
    ProductIdentityError,
    identity_error_payload,
    product_status_from_row,
    resolve_product_identities,
    resolve_product_identity,
    resolve_source_row_identity,
)
from lib.milvus_config import products_collection_name
from lib.product_read_repo import ProductReadUnavailable, ProductReadResult, get_product_read_repo

logger = structlog.get_logger()

router = APIRouter()


class CompareRequest(BaseModel):
    product_ids: list[str]

    @field_validator("product_ids", mode="before")
    @classmethod
    def normalize_ids(cls, value):
        return [str(v).strip() for v in (value or []) if str(v).strip()]


class SimilarRequest(BaseModel):
    product_ids: list[str]
    top_k: int = 10

    @field_validator("product_ids", mode="before")
    @classmethod
    def normalize_ids(cls, value):
        return [str(v).strip() for v in (value or []) if str(v).strip()]


class ProductPreviewRequest(BaseModel):
    product_ids: list[str]

    @field_validator("product_ids", mode="before")
    @classmethod
    def normalize_ids(cls, value):
        seen: set[str] = set()
        result: list[str] = []
        for raw in value or []:
            text = str(raw).strip()
            if text and text not in seen:
                seen.add(text)
                result.append(text)
        return result[:50]


def _read_metadata(*results: ProductReadResult | None) -> dict[str, Any]:
    for result in results:
        if result:
            return result.metadata()
    return {"data_source": "cloud"}


def _raise_identity_error(error: ProductIdentityError):
    raise HTTPException(error.status_code, identity_error_payload(error))


def _parse_json(raw: Any, fallback: Any):
    if raw is None:
        return fallback
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return fallback
    return fallback


def _money_from_cents(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value) / 100, 2)
    except (TypeError, ValueError):
        return None


def _rate_from_basis(value: Any) -> float | None:
    if value is None or str(value) == "":
        return None
    try:
        return round(float(value) / 100, 2)
    except (TypeError, ValueError):
        return None


def _best_price_cents(row: dict[str, Any]) -> Any:
    return row.get("product_price") or row.get("lowest_price")


async def _seller_by_source_row(
    source_row_id: int, *, fields: str = "*", include_deleted: bool = True
) -> tuple[dict | None, ProductReadResult]:
    repo = get_product_read_repo()
    deleted_clause = "" if include_deleted else " AND deleted = 0"
    result = await repo.query_one(
        f"SELECT {fields} FROM regimental_activity_seller WHERE id = %s{deleted_clause}",
        (source_row_id,),
    )
    return result.first, result


def _summary_from_seller(seller: dict[str, Any], identity: ProductIdentity | None = None) -> dict[str, Any]:
    platform_id = str(seller.get("product_id") or identity.product_id if identity else seller.get("product_id") or seller.get("id") or "")
    source_row_id = int(seller.get("id") or seller.get("source_row_id") or (identity.source_row_id if identity else 0) or 0)
    price_raw = _best_price_cents(seller)
    return {
        "product_id": platform_id,
        "source_row_id": source_row_id,
        "product_name": seller.get("product_name", ""),
        "sub_product_name": seller.get("sub_product_name") or None,
        "category_name": seller.get("category_name", ""),
        "shop_name": seller.get("shop_name", ""),
        "status": product_status_from_row(seller),
        "price": _money_from_cents(price_raw),
        "highest_price": _money_from_cents(seller.get("highest_price")),
        "lowest_price": _money_from_cents(seller.get("lowest_price")),
        "cost_price": _money_from_cents(seller.get("cos_fee")),
        "stock": seller.get("product_stock_num"),
        "commission_rate": _rate_from_basis(seller.get("commission_rate")),
        "common_commission_rate": _rate_from_basis(seller.get("common_commission_rate")),
        "service_rate": round(float(seller["service_rate"]), 2) if seller.get("service_rate") is not None else None,
        "sales_30d": int(seller.get("sales") or 0),
        "dsr": seller.get("dsr"),
        "logistics": seller.get("logistics_info", "") or "",
        "activity_name": seller.get("activity_name") or None,
        "free_sample": seller.get("free_sample") == 1,
        "image_url": seller.get("product_img") or "",
    }


async def _product_card(identity: ProductIdentity, similarity: float | None = None) -> dict[str, Any] | None:
    seller, _ = await _seller_by_source_row(
        identity.source_row_id,
        fields=(
            "id, product_id, product_name, sub_product_name, category_name, shop_name, "
            "product_img, product_price, highest_price, lowest_price, cos_fee, product_stock_num, "
            "commission_rate, common_commission_rate, service_rate, sales, dsr, logistics_info, "
            "activity_name, free_sample, product_online, deleted"
        ),
    )
    if not seller:
        return None
    card = _summary_from_seller(seller, identity)
    card["category"] = card.pop("category_name")
    card["commission"] = card.pop("commission_rate")
    card["sales_volume_30d"] = card["sales_30d"]
    card["positive_rate"] = seller.get("dsr") or 0
    if similarity is not None:
        card["similarity"] = round(float(similarity), 4)
    return card


@router.get("/product/{product_id}")
async def get_product_detail(product_id: str):
    """Fetch product detail by employee-facing platform product_id."""
    try:
        identity = await resolve_product_identity(product_id, require_online=False)
    except ProductIdentityError as e:
        _raise_identity_error(e)
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])

    try:
        seller_result = await get_product_read_repo().query_one(
            "SELECT * FROM regimental_activity_seller WHERE id = %s",
            (identity.source_row_id,),
        )
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])
    seller = seller_result.first
    if not seller:
        raise HTTPException(404, {"error": "product_not_found", "message": "product was not found"})

    detail_result = None
    detail = None
    if identity.product_id:
        detail_result = await get_product_read_repo().query_one(
            "SELECT * FROM regimental_seller_detail WHERE product_id = %s",
            (identity.product_id,),
        )
        detail = detail_result.first

    skus_result = await get_product_read_repo().query(
        "SELECT * FROM regimental_goods_sku WHERE seller_id = %s",
        (identity.source_row_id,),
    )

    detail_json: dict[str, Any] = {}
    if detail:
        for key in (
            "base_info", "promotion_info", "comment_info", "month_sale_data",
            "share_info", "brand_info", "tags", "coupon_info", "presell_info",
            "rights_info", "logistics_info", "qualification_info", "shop_info",
        ):
            detail_json[key] = _parse_json(detail.get(key), detail.get(key))

    status = product_status_from_row(seller)
    is_online = status == "online"
    platform = seller.get("data_from", "") or ""
    basic = {
        "product_name": seller.get("product_name", ""),
        "sub_product_name": seller.get("sub_product_name", "") or None,
        "shop_name": seller.get("shop_name", ""),
        "category_name": seller.get("category_name", ""),
        "platform": platform,
        "platform_product_id": identity.product_id,
        "status": status,
        "create_time": str(seller.get("create_time", "")) if seller.get("create_time") else "",
        "promotion_url": seller.get("promotion_url", "") or "",
    }

    price_raw = _best_price_cents(seller)
    price = {
        "price": _money_from_cents(price_raw),
        "highest_price": _money_from_cents(seller.get("highest_price")),
        "lowest_price": _money_from_cents(seller.get("lowest_price")),
        "cost_price": _money_from_cents(seller.get("cos_fee")),
        "stock": seller.get("product_stock_num"),
        "stock_text": seller.get("product_stock", "") or "",
    }

    commission = {
        "captain_rate": _rate_from_basis(seller.get("commission_rate")),
        "common_rate": _rate_from_basis(seller.get("common_commission_rate")),
        "service_rate": round(float(seller["service_rate"]), 2) if seller.get("service_rate") is not None else None,
    }
    promotion_info = detail_json.get("promotion_info", {})
    if isinstance(promotion_info, dict):
        if promotion_info.get("cosRatio") is not None:
            commission["detail_cos_ratio"] = promotion_info["cosRatio"]
        if promotion_info.get("cosFee") is not None:
            commission["detail_cos_fee"] = promotion_info["cosFee"]

    sales = {
        "sales_30d": seller.get("sales"),
        "payment_num": seller.get("payment_num"),
        "payment_amount": _money_from_cents(seller.get("payment_amount")) or 0,
        "settlement_num": seller.get("settlement_num"),
        "settlement_amount": _money_from_cents(seller.get("settlement_amount")) or 0,
    }
    comment_info = detail_json.get("comment_info", {})
    if isinstance(comment_info, dict):
        sales["comment_score"] = comment_info.get("commentScore")
        sales["comment_num"] = comment_info.get("commentNum")
    month_sale = detail_json.get("month_sale_data", {})
    if isinstance(month_sale, dict):
        sales["month_orders"] = month_sale.get("orderNum")
        sales["month_views"] = month_sale.get("viewNum")

    supplier = {
        "shop_name": seller.get("shop_name", ""),
        "shop_id": seller.get("shop_id"),
        "dsr": seller.get("dsr"),
    }
    shop_info = detail_json.get("shop_info", {})
    if isinstance(shop_info, dict):
        scores = shop_info.get("shopTotalScore", {})
        if isinstance(scores, dict):
            for key in ("shopScore", "productScore", "serviceScore"):
                score = scores.get(key, {})
                if isinstance(score, dict):
                    supplier[f"score_{key}"] = score.get("score")
                    supplier[f"score_{key}_text"] = score.get("text")
    brand_info = detail_json.get("brand_info", {})
    if isinstance(brand_info, dict):
        supplier["brand_name"] = brand_info.get("brandNameCn") or brand_info.get("brandNameEn") or None

    logistics_info = detail_json.get("logistics_info", {})
    logistics = {
        "text": (logistics_info.get("text") if isinstance(logistics_info, dict) else "") or seller.get("logistics_info", "") or "",
        "post_free": logistics_info.get("postFree") if isinstance(logistics_info, dict) else None,
    }

    promotion = {
        "activity_name": seller.get("activity_name") or None,
        "free_sample": seller.get("free_sample") == 1,
        "free_sample_condition": seller.get("free_sample_condition"),
    }
    coupon_info = detail_json.get("coupon_info", {})
    if isinstance(coupon_info, dict):
        coupons = coupon_info.get("availableCoupons", [])
        promotion["coupons"] = coupons if coupons else None
    presell_info = detail_json.get("presell_info", {})
    if isinstance(presell_info, dict):
        promotion["presell_type"] = str(presell_info.get("presellType"))
    rights_info = detail_json.get("rights_info", {})
    if isinstance(rights_info, dict):
        promotion["is_assured"] = rights_info.get("isAssured")

    images = [seller.get("product_img")] if seller.get("product_img") else []
    base_info = detail_json.get("base_info", {})
    if isinstance(base_info, dict):
        for img_key in ("mainImages", "detailImages", "images", "imgs"):
            imgs = base_info.get(img_key)
            if isinstance(imgs, list):
                for img in imgs:
                    if isinstance(img, str) and img not in images:
                        images.append(img)

    sku_data = []
    for sku_row in skus_result.rows:
        sku = _parse_json(sku_row.get("sku"), None)
        if isinstance(sku, dict) and "specs" in sku:
            sku_data.append(sku["specs"])

    return {
        "product_id": identity.product_id,
        "source_row_id": identity.source_row_id,
        "identity": identity.as_dict(),
        "basic": basic,
        "price": price,
        "commission": commission,
        "sales": sales,
        "supplier": supplier,
        "logistics": logistics,
        "promotion": promotion,
        "images": images,
        "sku": sku_data,
        "has_detail": detail is not None,
        "has_sku": len(sku_data) > 0,
        **_read_metadata(seller_result, detail_result, skus_result),
    }


@router.post("/compare")
async def compare_products(req: CompareRequest):
    if len(req.product_ids) < 2:
        raise HTTPException(400, "at least 2 product ids are required")
    if len(req.product_ids) > 5:
        raise HTTPException(400, "at most 5 products can be compared")

    results = []
    read_results: list[ProductReadResult] = []
    for raw_id in req.product_ids:
        try:
            identity = await resolve_product_identity(raw_id, require_online=False)
            seller, seller_result = await _seller_by_source_row(
                identity.source_row_id,
                fields=(
                    "id, product_id, product_name, sub_product_name, category_name, shop_name, "
                    "product_price, highest_price, lowest_price, cos_fee, product_stock_num, "
                    "commission_rate, common_commission_rate, service_rate, sales, payment_num, "
                    "dsr, logistics_info, activity_name, free_sample, free_sample_condition, product_online, deleted"
                ),
            )
            read_results.append(seller_result)
            if not seller:
                results.append({"product_id": raw_id, "error": "product_not_found"})
                continue
            item = _summary_from_seller(seller, identity)
            try:
                detail_result = await get_product_read_repo().query_one(
                    "SELECT comment_info FROM regimental_seller_detail WHERE product_id = %s",
                    (identity.product_id,),
                )
                read_results.append(detail_result)
                comment_info = _parse_json((detail_result.first or {}).get("comment_info"), {})
                if isinstance(comment_info, dict):
                    item["comment_score"] = comment_info.get("commentScore")
            except Exception:
                item["comment_score"] = None
            results.append(item)
        except ProductIdentityError as e:
            results.append({"product_id": raw_id, **identity_error_payload(e)})
        except ProductReadUnavailable as e:
            raise HTTPException(503, str(e)[:200])

    return {"products": results, **_read_metadata(*read_results)}


@router.post("/similar")
async def similar_products(req: SimilarRequest):
    from pymilvus import MilvusClient

    if len(req.product_ids) < 1:
        raise HTTPException(400, "at least 1 product id is required")
    if len(req.product_ids) > 5:
        raise HTTPException(400, "at most 5 source products are supported")

    try:
        identities = await resolve_product_identities(req.product_ids, require_online=False)
    except ProductIdentityError as e:
        _raise_identity_error(e)
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])

    source_cards = [card for identity in identities if (card := await _product_card(identity))]
    if not source_cards:
        raise HTTPException(404, "source products were not found")
    source = dict(source_cards[0])
    source["count"] = len(identities)

    try:
        milvus_host = os.environ.get("MILVUS_HOST", "127.0.0.1")
        milvus_port = int(os.environ.get("MILVUS_PORT", "19530"))
        mc = MilvusClient(uri=f"http://{milvus_host}:{milvus_port}", timeout=30)
        collection = products_collection_name()

        source_row_ids = [identity.source_row_id for identity in identities]
        source_vectors = mc.get(
            collection_name=collection,
            ids=source_row_ids,
            output_fields=["description_vec"],
        )
        if not source_vectors:
            raise HTTPException(404, "source product vectors are missing")

        vectors = [row["description_vec"] for row in source_vectors if row.get("description_vec")]
        if not vectors:
            raise HTTPException(404, "source product vectors are empty")

        dim = len(vectors[0])
        avg_vector = [0.0] * dim
        for vector in vectors:
            for i in range(dim):
                avg_vector[i] += vector[i]
        for i in range(dim):
            avg_vector[i] /= len(vectors)

        search_results = mc.search(
            collection_name=collection,
            data=[avg_vector],
            limit=max(req.top_k * 8, 20),
            output_fields=["source_row_id", "product_id", "status"],
        )

        seen_source_rows = {str(identity.source_row_id) for identity in identities}
        candidates: list[dict[str, Any]] = []
        for hits in search_results:
            for hit in hits:
                entity = hit.get("entity", {})
                raw_source_row_id = str(entity.get("source_row_id") or hit.get("id", "")).strip()
                if not raw_source_row_id or raw_source_row_id in seen_source_rows:
                    continue
                try:
                    identity = await resolve_source_row_identity(raw_source_row_id, require_online=False)
                except (ProductIdentityError, ProductReadUnavailable):
                    continue
                if str(identity.source_row_id) in seen_source_rows:
                    continue
                card = await _product_card(identity, similarity=hit.get("distance", 0))
                if not card:
                    continue
                seen_source_rows.add(str(identity.source_row_id))
                candidates.append(card)
                if len(candidates) >= req.top_k:
                    break
            if len(candidates) >= req.top_k:
                break

        for candidate in candidates:
            reasons = []
            if (candidate.get("commission") or 0) > (source.get("commission") or 0):
                reasons.append("higher commission")
            if (candidate.get("price") or 999999) < (source.get("price") or 999999) * 0.8:
                reasons.append("lower price")
            if (candidate.get("sales_30d") or 0) > 10000:
                reasons.append("validated sales")
            candidate["reason"] = ", ".join(reasons) if reasons else "similar positioning"

    except HTTPException:
        raise
    except Exception as e:
        logger.error("similar_error", error=str(e))
        raise HTTPException(503, f"similar recommendation unavailable: {str(e)[:150]}")

    return {"source": source, "recommendations": candidates[:req.top_k], "data_source": "cloud"}


@router.get("/products/search")
async def search_products(q: str = "", mode: str = "name", limit: int = 20):
    if not q.strip():
        return []
    repo = get_product_read_repo()
    limit = min(limit, 50)
    q = q.strip()
    try:
        if mode == "id":
            identity = await resolve_product_identity(q, require_online=False)
            result = await repo.query(
                """
                SELECT id, product_id, product_name, category_name,
                       COALESCE(NULLIF(product_price,0), lowest_price) AS price_cents,
                       commission_rate AS commission_basis, deleted, product_online,
                       sales, product_img
                FROM regimental_activity_seller
                WHERE id = %s
                LIMIT %s
                """,
                (identity.source_row_id, limit),
            )
        else:
            result = await repo.query(
                """
                SELECT id, product_id, product_name, category_name,
                       COALESCE(NULLIF(product_price,0), lowest_price) AS price_cents,
                       commission_rate AS commission_basis, deleted, product_online,
                       sales, product_img
                FROM regimental_activity_seller
                WHERE product_name LIKE %s
                ORDER BY deleted ASC, product_online DESC, sales DESC LIMIT %s
                """,
                (f"%{q}%", limit),
            )
    except ProductIdentityError:
        return []
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])

    metadata = result.metadata()
    return [
        {
            "id": str(row.get("product_id") or ""),
            "product_id": str(row.get("product_id") or ""),
            "source_row_id": int(row.get("id") or 0),
            "product_name": row.get("product_name", ""),
            "category_name": row.get("category_name", ""),
            "price": _money_from_cents(row.get("price_cents")),
            "commission": _rate_from_basis(row.get("commission_basis")),
            "sales": int(row.get("sales") or 0),
            "status": product_status_from_row(row),
            "image_url": row.get("product_img", "") or "",
            **metadata,
        }
        for row in result.rows
    ]


@router.post("/products/preview")
async def product_previews(req: ProductPreviewRequest):
    if not req.product_ids:
        return {"items": [], "missing": []}

    try:
        identities = []
        missing: list[str] = []
        for raw_id in req.product_ids:
            try:
                identities.append(await resolve_product_identity(raw_id, require_online=False))
            except ProductIdentityError:
                missing.append(raw_id)
        if not identities:
            return {"items": [], "missing": missing, "data_source": "cloud"}

        row_ids = [identity.source_row_id for identity in identities]
        placeholders = ",".join(["%s"] * len(row_ids))
        result = await get_product_read_repo().query(
            f"""
            SELECT id, product_id, product_name, category_name, shop_name,
                   COALESCE(NULLIF(product_price,0), lowest_price) AS price_cents,
                   commission_rate AS commission_basis, deleted, product_online,
                   sales, product_img
            FROM regimental_activity_seller
            WHERE id IN ({placeholders})
            """,
            tuple(row_ids),
        )
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])

    by_row_id = {int(row.get("id") or 0): row for row in result.rows}
    items = []
    for identity in identities:
        row = by_row_id.get(identity.source_row_id)
        if not row:
            missing.append(identity.product_id)
            continue
        items.append({
            "id": str(row.get("product_id") or identity.product_id),
            "product_id": str(row.get("product_id") or identity.product_id),
            "source_row_id": int(row.get("id") or identity.source_row_id),
            "product_name": row.get("product_name", ""),
            "category_name": row.get("category_name", ""),
            "shop_name": row.get("shop_name", ""),
            "price": _money_from_cents(row.get("price_cents")),
            "commission": _rate_from_basis(row.get("commission_basis")),
            "sales": int(row.get("sales") or 0),
            "status": product_status_from_row(row),
            "image_url": row.get("product_img", "") or "",
        })

    return {"items": items, "missing": missing, **result.metadata()}
