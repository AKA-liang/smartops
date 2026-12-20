import os

from fastapi import APIRouter, HTTPException, Query
from lib.agent_pool import get_agent_pool
from lib.product_read_repo import ProductReadUnavailable, get_product_read_repo

router = APIRouter()


def _money_or_none(value):
    return round(float(value), 2) if value is not None else None


async def _trends_category_products_response(name: str):
    repo = get_product_read_repo()
    try:
        result = await repo.query("""
            SELECT id AS source_row_id, product_id, product_name, category_name, sales,
                   COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price,
                   commission_rate/100 as commission
            FROM regimental_activity_seller
            WHERE deleted = 0 AND product_online = 1
              AND category_name = %s
            ORDER BY sales DESC
            LIMIT 10
        """, (name,))
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])
    metadata = result.metadata()
    return [{"id": str(r.get("product_id") or ""), "productId": str(r.get("product_id") or ""),
             "source_row_id": int(r.get("source_row_id") or 0),
             "name": r["product_name"], "category": r["category_name"],
             "sales": int(r["sales"]), "price": _money_or_none(r["price"]),
             "commission": _money_or_none(r["commission"]), **metadata} for r in result.rows]


@router.get("/trends/categories")
async def trends_categories(period: str = "7d"):
    if period not in ("7d", "30d"):
        raise HTTPException(400, "period must be 7d or 30d")
    interval_days = 7 if period == "7d" else 30
    pool = await get_agent_pool()
    rows = await pool.query("""
        SELECT categoryName as category,
               MAX(productCount) - MIN(productCount) as growth,
               MAX(productCount) as product_count,
               ROUND(AVG(avgPrice), 2) as avg_price,
               ROUND(AVG(avgCommission), 2) as avg_commission,
               ROUND(AVG(avgSales30d), 0) as avg_sales,
               MAX(totalSales30d) as total_sales
        FROM TrendSnapshot
        WHERE snapshotTime >= NOW() - INTERVAL %s DAY
        GROUP BY categoryName
        ORDER BY growth DESC, avg_sales DESC
        LIMIT 20
    """, (interval_days,))
    return [{
        "category": r["category"],
        "growth": int(r["growth"] or 0),
        "product_count": int(r["product_count"] or 0),
        "avg_price": float(r["avg_price"] or 0),
        "avg_commission": float(r["avg_commission"] or 0),
        "avg_sales": float(r["avg_sales"] or 0),
        "total_sales": int(r["total_sales"] or 0),
    } for r in rows]


@router.get("/trends/category-products")
async def trends_category_products_by_query(category: str = Query(..., min_length=1)):
    return await _trends_category_products_response(category)


@router.get("/trends/categories/{name}/products")
async def trends_category_products(name: str):
    return await _trends_category_products_response(name)


@router.get("/trends/hot")
async def trends_hot(limit: int = 50, type: str = Query("new")):
    if type not in ("new", "resurgence", "all"):
        raise HTTPException(400, "type must be new, resurgence, or all")

    min_new_sales = int(os.environ.get("TREND_NEW_MIN_SALES", "50"))
    min_resurgence_sales = int(os.environ.get("TREND_RESURGENCE_MIN_SALES", "500"))

    repo = get_product_read_repo()
    limit_val = min(limit, 200)
    results: list[dict] = []
    metadata = {"data_source": "cloud"}

    if type in ("new", "all"):
        try:
            result = await repo.query(f"""
            SELECT id AS source_row_id, product_id, product_name, category_name, sales,
                   COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price,
                   commission_rate/100 as commission
            FROM regimental_activity_seller
            WHERE deleted = 0 AND product_online = 1
              AND create_time >= NOW() - INTERVAL 7 DAY
              AND sales >= {min_new_sales}
            ORDER BY sales DESC, commission_rate DESC
            LIMIT %s
        """, (limit_val,))
        except ProductReadUnavailable as e:
            raise HTTPException(503, str(e)[:200])
        metadata = result.metadata()
        for r in result.rows:
            results.append({"id": str(r.get("product_id") or ""), "productId": str(r.get("product_id") or ""),
                            "source_row_id": int(r.get("source_row_id") or 0),
                            "name": r["product_name"], "category": r["category_name"],
                            "sales": int(r["sales"]), "price": _money_or_none(r["price"]),
                            "commission": _money_or_none(r["commission"]), "type": "new", **metadata})

    if type in ("resurgence", "all"):
        try:
            result = await repo.query(f"""
            SELECT id AS source_row_id, product_id, product_name, category_name, sales,
                   COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price,
                   commission_rate/100 as commission
            FROM regimental_activity_seller
            WHERE deleted = 0 AND product_online = 1
              AND create_time < NOW() - INTERVAL 7 DAY
              AND sales >= {min_resurgence_sales}
            ORDER BY sales DESC, commission_rate DESC
            LIMIT %s
        """, (limit_val,))
        except ProductReadUnavailable as e:
            raise HTTPException(503, str(e)[:200])
        metadata = result.metadata()
        for r in result.rows:
            results.append({"id": str(r.get("product_id") or ""), "productId": str(r.get("product_id") or ""),
                            "source_row_id": int(r.get("source_row_id") or 0),
                            "name": r["product_name"], "category": r["category_name"],
                            "sales": int(r["sales"]), "price": _money_or_none(r["price"]),
                            "commission": _money_or_none(r["commission"]), "type": "resurgence", **metadata})

    if type == "all":
        results.sort(key=lambda x: x.get("sales", 0), reverse=True)
        results = results[:limit_val]

    return results


@router.get("/trends/commission")
async def trends_commission():
    pool = await get_agent_pool()
    rows = await pool.query("""
        SELECT categoryName as category, ROUND(AVG(avgCommission), 2) as commission
        FROM TrendSnapshot
        WHERE snapshotTime >= NOW() - INTERVAL 7 DAY
        GROUP BY categoryName
        ORDER BY commission DESC
        LIMIT 20
    """)
    return [{"category": r["category"], "commission": float(r["commission"] or 0)} for r in rows]


@router.get("/trends/snapshot-time")
async def trends_snapshot_time():
    pool = await get_agent_pool()
    rows = await pool.query("SELECT MAX(snapshotTime) as ts FROM TrendSnapshot")
    ts = rows[0]["ts"] if rows and rows[0]["ts"] else None
    return {"latest_snapshot": str(ts) if ts else "暂无数据"}


@router.post("/trends/collect")
async def trends_collect():
    try:
        from lib.trend_collector import collect_snapshot
        result = await collect_snapshot()
        if isinstance(result, dict) and result.get("status") == "skipped":
            raise HTTPException(409, result.get("reason") or "collect_locked")
        if isinstance(result, dict) and result.get("status") == "failed":
            raise HTTPException(503, result.get("error") or result.get("reason") or "collect_failed")
        return result or {"status": "collected"}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(503, f"采集失败: {str(e)[:150]}")
