import os
import re

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import structlog

from lib.milvus_config import products_collection_name
from lib.readonly_pool import get_readonly_pool

logger = structlog.get_logger()

router = APIRouter()


class ShopSimilarRequest(BaseModel):
    shop_id: str
    top_k: int = 10


def _price_expr() -> str:
    return "COALESCE(NULLIF(product_price, 0), NULLIF(lowest_price, 0), NULLIF(highest_price, 0)) / 100"


def _commission_expr() -> str:
    return "ABS(CAST(IFNULL(NULLIF(commission_rate, ''), '0') AS DECIMAL(12,2))) / 100"


def _money_or_none(value):
    if value is None:
        return None
    return round(float(value), 2)


def _normalize_shop_phone(value) -> tuple[str | None, str]:
    text = str(value or "").strip()
    if not text:
        return None, "unavailable"
    compact = re.sub(r"[\s\-()（）]", "", text)
    is_mobile = re.fullmatch(r"1[3-9]\d{9}", compact) is not None
    is_landline = re.fullmatch(r"0\d{2,3}\d{7,8}", compact) is not None
    if is_mobile or is_landline:
        return text, "available"
    return None, "encrypted_or_unavailable"


def _shop_contact_fields(value) -> dict:
    phone, status = _normalize_shop_phone(value)
    return {"shop_phone": phone, "contact_status": status}


def _build_shop_search_where(q: str, mode: str) -> tuple[str, list]:
    terms = [item.strip() for item in q.split() if item.strip()] if mode == "keyword" else [q.strip()]
    if not terms:
        raise HTTPException(400, "q is required")
    conditions = []
    params: list = []
    for term in terms:
        conditions.append("(shop_name LIKE %s OR CAST(shop_id AS CHAR) LIKE %s)")
        params.extend([f"%{term}%", f"%{term}%"])
    return " AND ".join(conditions), params


@router.get("/shops/search")
async def search_shops(
    q: str = Query(..., min_length=1),
    mode: str = Query("fuzzy", pattern="^(fuzzy|keyword)$"),
    limit: int = Query(20, ge=1, le=100),
):
    pool = await get_readonly_pool()
    search_where, params = _build_shop_search_where(q, mode)
    rows = await pool.query(
        f"""
        SELECT
          CAST(shop_id AS CHAR) AS shop_id,
          shop_name,
          MAX(shop_phone) AS shop_phone,
          MAX(dsr) AS dsr,
          COUNT(*) AS product_count,
          COALESCE(SUM(sales), 0) AS total_sales_30d,
          ROUND(AVG({_price_expr()}), 2) AS avg_price,
          GROUP_CONCAT(DISTINCT category_name ORDER BY category_name SEPARATOR ',') AS categories,
          MAX(update_time) AS updated_at
        FROM regimental_activity_seller
        WHERE deleted = 0
          AND shop_id IS NOT NULL
          AND shop_name IS NOT NULL
          AND {search_where}
        GROUP BY shop_id, shop_name
        ORDER BY product_count DESC, total_sales_30d DESC
        LIMIT %s
        """,
        (*params, limit),
    )
    return [
        {
            "shop_id": str(r["shop_id"]),
            "shop_name": r["shop_name"],
            **_shop_contact_fields(r.get("shop_phone")),
            "dsr": r.get("dsr") or None,
            "product_count": int(r["product_count"] or 0),
            "total_sales_30d": int(r["total_sales_30d"] or 0),
            "avg_price": _money_or_none(r.get("avg_price")),
            "categories": (r["categories"] or "").split(",") if r.get("categories") else [],
            "updated_at": r.get("updated_at"),
        }
        for r in rows
    ]


@router.get("/shops/{shop_id}")
async def get_shop_detail(
    shop_id: str,
    q: str = "",
    category: str = "",
    sort: str = Query("sales_desc", pattern="^(sales_desc|price_desc|price_asc|commission_desc|updated_desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
):
    pool = await get_readonly_pool()
    shop_rows = await pool.query(
        f"""
        SELECT
          CAST(shop_id AS CHAR) AS shop_id,
          shop_name,
          MAX(shop_phone) AS shop_phone,
          MAX(dsr) AS dsr,
          COUNT(*) AS product_count,
          COALESCE(SUM(sales), 0) AS total_sales_30d,
          ROUND(AVG({_price_expr()}), 2) AS avg_price,
          GROUP_CONCAT(DISTINCT category_name ORDER BY category_name SEPARATOR ',') AS categories,
          MAX(update_time) AS updated_at
        FROM regimental_activity_seller
        WHERE deleted = 0 AND shop_id = %s
        GROUP BY shop_id, shop_name
        LIMIT 1
        """,
        (shop_id,),
    )
    if not shop_rows:
        raise HTTPException(404, "店铺不存在或暂无商品")

    conditions = ["deleted = 0", "shop_id = %s"]
    params: list = [shop_id]
    if q:
        conditions.append("(product_name LIKE %s OR CAST(product_id AS CHAR) LIKE %s)")
        params.extend([f"%{q}%", f"%{q}%"])
    if category:
        conditions.append("category_name = %s")
        params.append(category)

    order_map = {
        "sales_desc": "sales DESC, source_row_id DESC",
        "price_desc": "price DESC, source_row_id DESC",
        "price_asc": "price ASC, source_row_id DESC",
        "commission_desc": "commission DESC, sales DESC",
        "updated_desc": "update_time DESC, source_row_id DESC",
    }
    order_clause = order_map[sort]
    where = " AND ".join(conditions)
    offset = (page - 1) * page_size

    count_rows = await pool.query(
        f"SELECT COUNT(*) AS total FROM regimental_activity_seller WHERE {where}",
        tuple(params),
    )
    product_rows = await pool.query(
        f"""
        SELECT *
        FROM (
          SELECT
            id AS source_row_id,
            CAST(product_id AS CHAR) AS product_id,
            product_name,
            shop_name,
            category_name,
            {_price_expr()} AS price,
            {_commission_expr()} AS commission,
            sales,
            product_img,
            product_online,
            update_time
          FROM regimental_activity_seller
          WHERE {where}
        ) t
        ORDER BY {order_clause}
        LIMIT %s OFFSET %s
        """,
        (*params, page_size, offset),
    )

    shop = shop_rows[0]
    return {
        "shop": {
            "shop_id": str(shop["shop_id"]),
            "shop_name": shop["shop_name"],
            **_shop_contact_fields(shop.get("shop_phone")),
            "dsr": shop.get("dsr") or None,
            "product_count": int(shop["product_count"] or 0),
            "total_sales_30d": int(shop["total_sales_30d"] or 0),
            "avg_price": _money_or_none(shop.get("avg_price")),
            "categories": (shop["categories"] or "").split(",") if shop.get("categories") else [],
            "updated_at": shop.get("updated_at"),
        },
        "products": [
            {
                "source_row_id": int(r["source_row_id"]),
                "product_id": str(r["product_id"] or ""),
                "product_name": r["product_name"],
                "category_name": r["category_name"] or "",
                "price": _money_or_none(r.get("price")),
                "commission": _money_or_none(r.get("commission")),
                "sales": int(r["sales"] or 0),
                "image_url": r.get("product_img") or "",
                "product_online": int(r.get("product_online") or 0),
                "updated_at": r.get("update_time"),
            }
            for r in product_rows
        ],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": int(count_rows[0]["total"] or 0),
        },
    }


@router.post("/shops/similar")
async def similar_shops(req: ShopSimilarRequest):
    from pymilvus import MilvusClient

    pool = await get_readonly_pool()

    top_rows = await pool.query(
        "SELECT id FROM regimental_activity_seller "
        "WHERE shop_id = %s "
        "ORDER BY deleted ASC, product_online DESC, sales DESC LIMIT 5",
        (req.shop_id,),
    )
    if not top_rows:
        raise HTTPException(404, "店铺不存在或暂无商品")
    source_ids = [r["id"] for r in top_rows]

    milvus_host = os.environ.get("MILVUS_HOST", "127.0.0.1")
    milvus_port = int(os.environ.get("MILVUS_PORT", "19530"))
    mc = MilvusClient(uri=f"http://{milvus_host}:{milvus_port}", timeout=30)
    collection = products_collection_name()

    source_vectors = mc.get(
        collection_name=collection,
        ids=[int(pid) for pid in source_ids],
        output_fields=["description_vec"],
    )
    vectors = [sv["description_vec"] for sv in source_vectors if sv.get("description_vec")]
    if not vectors:
        raise HTTPException(404, "店铺商品未同步到 Milvus")

    dim = len(vectors[0])
    avg_vector = [sum(vectors[j][i] for j in range(len(vectors))) / len(vectors) for i in range(dim)]

    search_results = mc.search(
        collection_name=collection,
        data=[avg_vector],
        limit=req.top_k * 20,
        output_fields=["source_row_id", "product_id", "status"],
    )

    similar_products: list[dict] = []
    seen = set()
    for hits in search_results:
        for hit in hits:
            entity = hit.get("entity", {})
            source_row_id = entity.get("source_row_id") or hit.get("id")
            if source_row_id is None or str(source_row_id) in seen:
                continue
            seen.add(str(source_row_id))
            similar_products.append({
                "source_row_id": int(source_row_id),
                "product_id": str(entity.get("product_id") or ""),
                "similarity": round(hit.get("distance", 0), 4),
            })

    if not similar_products:
        return {"source_shop_id": req.shop_id, "recommendations": []}

    row_id_list = [p["source_row_id"] for p in similar_products]
    placeholders = ",".join(["%s"] * len(row_id_list))
    shop_rows = await pool.query(
        f"SELECT CAST(shop_id AS CHAR) AS shop_id, shop_name, MAX(shop_phone) AS shop_phone, MAX(dsr) AS dsr, "
        f"COUNT(*) AS overlap_count "
        f"FROM regimental_activity_seller "
        f"WHERE id IN ({placeholders}) AND shop_id != %s "
        f"GROUP BY shop_id, shop_name "
        f"ORDER BY overlap_count DESC LIMIT %s",
        (*row_id_list, req.shop_id, req.top_k),
    )

    return {
        "source_shop_id": req.shop_id,
        "recommendations": [
            {
                "shop_id": str(r["shop_id"]),
                "shop_name": r["shop_name"],
                **_shop_contact_fields(r.get("shop_phone")),
                "dsr": r.get("dsr") or None,
                "overlap_count": int(r["overlap_count"] or 0),
            }
            for r in shop_rows
        ],
    }
