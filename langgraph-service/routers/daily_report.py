import json

from fastapi import APIRouter, HTTPException, Query
from lib.report_generator import generate_daily_report

router = APIRouter()


def _json_or_default(value, default):
    if value is None:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _default_insight(row):
    return {
        "headline": "今日选品日报已生成",
        "summary": "暂无自动洞察，可先查看关键指标、类目拆解和商品榜单。",
        "bullets": [
            f"当前在线商品 {int(row.get('totalOnline') or 0):,}，新增商品 {int(row.get('newProducts') or 0):,}。",
            f"平均佣金 {float(row.get('avgCommission') or 0):.2f}%。",
        ],
        "riskLevel": "low",
    }


def _serialize_report(row):
    return {
        "date": str(row["reportDate"]),
        "new_products": int(row["newProducts"]),
        "total_online": int(row["totalOnline"]),
        "avg_commission": float(row["avgCommission"] or 0),
        "top_sales": _json_or_default(row.get("topSales"), []),
        "top_commission": _json_or_default(row.get("topCommission"), []),
        "category_growth": _json_or_default(row.get("categoryGrowth"), []),
        "anomalies": _json_or_default(row.get("anomalies"), []),
        "insight_summary": _json_or_default(row.get("insightSummary"), _default_insight(row)),
        "action_items": _json_or_default(row.get("actionItems"), []),
        "category_products": _json_or_default(row.get("categoryProducts"), {}),
        "generated_at": str(row["generatedAt"]),
    }


def _money_or_none(value):
    return round(float(value), 2) if value is not None else None


def _serialize_category_product(row, metadata=None):
    metadata = metadata or {}
    return {
        "id": int(row["id"]),
        "name": row.get("product_name") or "",
        "category": row.get("category_name") or "",
        "product_img": row.get("product_img") or "",
        "shop_name": row.get("shop_name") or "",
        "dsr": float(row.get("dsr") or 0),
        "sales": int(row.get("sales") or 0),
        "price": _money_or_none(row.get("price")),
        "commission": _money_or_none(row.get("commission")),
        **metadata,
    }


def _snapshot_category_products(row, category: str, sort: str, limit: int) -> tuple[bool, list[dict]]:
    snapshot = _json_or_default(row.get("categoryProducts"), None) if row else None
    if not isinstance(snapshot, dict):
        return False, []
    categories = snapshot.get("categories")
    if not isinstance(categories, dict):
        return False, []
    bucket = categories.get(category)
    if not isinstance(bucket, dict):
        return True, []
    products = bucket.get(sort)
    if not isinstance(products, list):
        return True, []
    return True, products[:limit]


@router.get("/daily-report/latest")
async def daily_report_latest():
    from lib.agent_pool import get_agent_pool

    pool = await get_agent_pool()
    rows = await pool.query("SELECT * FROM DailyReport ORDER BY reportDate DESC LIMIT 1")
    row = rows[0] if rows else None
    if not row:
        return {"message": "暂无日报数据"}
    return _serialize_report(row)


@router.get("/daily-report/history")
async def daily_report_history():
    from lib.agent_pool import get_agent_pool

    pool = await get_agent_pool()
    rows = await pool.query("SELECT reportDate FROM DailyReport ORDER BY reportDate DESC LIMIT 90")
    return [str(r["reportDate"])[:10] for r in rows]


@router.get("/daily-report/{date}")
async def daily_report_by_date(date: str):
    from lib.agent_pool import get_agent_pool

    pool = await get_agent_pool()
    rows = await pool.query("SELECT * FROM DailyReport WHERE reportDate = %s", (date,))
    row = rows[0] if rows else None
    if not row:
        return {"message": "该日期暂无数据"}
    return _serialize_report(row)


@router.get("/daily-report/{date}/categories/{category}/products")
async def daily_report_category_products(
    date: str,
    category: str,
    sort: str = Query("sales"),
    limit: int = Query(10, ge=1, le=50),
):
    return await _daily_report_category_products_response(date, category, sort, limit)


@router.get("/daily-report/{date}/category-products")
async def daily_report_category_products_by_query(
    date: str,
    category: str = Query(..., min_length=1),
    sort: str = Query("sales"),
    limit: int = Query(10, ge=1, le=50),
):
    return await _daily_report_category_products_response(date, category, sort, limit)


async def _daily_report_category_products_response(date: str, category: str, sort: str, limit: int):
    if sort not in ("sales", "commission"):
        raise HTTPException(400, "sort must be sales or commission")

    from lib.agent_pool import get_agent_pool

    pool = await get_agent_pool()
    rows = await pool.query("SELECT categoryProducts FROM DailyReport WHERE reportDate = %s", (date,))
    row = rows[0] if rows else None
    snapshot_available, products = _snapshot_category_products(row, category, sort, limit)
    return {
        "category": category,
        "sort": sort,
        "snapshot_available": snapshot_available,
        "products": products,
    }


@router.get("/daily-report/{date}/categories")
async def daily_report_categories(date: str):
    from lib.agent_pool import get_agent_pool

    pool = await get_agent_pool()
    ts_rows = await pool.query(
        "SELECT MAX(snapshotTime) as ts FROM TrendSnapshot WHERE DATE(snapshotTime) = %s",
        (date,),
    )
    if not ts_rows or not ts_rows[0]["ts"]:
        return {"categories": []}
    rows = await pool.query(
        """SELECT categoryName, productCount, avgPrice, avgCommission, avgSales30d, newProducts1h
           FROM TrendSnapshot WHERE snapshotTime = %s ORDER BY productCount DESC""",
        (ts_rows[0]["ts"],),
    )
    return {
        "categories": [
            {
                "category": r["categoryName"],
                "product_count": int(r["productCount"]),
                "avg_price": float(r["avgPrice"] or 0),
                "avg_commission": float(r["avgCommission"] or 0),
                "avg_sales": float(r["avgSales30d"] or 0),
                "new_1h": int(r["newProducts1h"] or 0),
            }
            for r in rows
        ]
    }


@router.post("/daily-report/generate")
async def daily_report_generate():
    ok = await generate_daily_report()
    if not ok:
        raise HTTPException(500, "daily report generation failed")
    return {"status": "generated"}
