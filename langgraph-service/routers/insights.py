import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import structlog
from fastapi import APIRouter, HTTPException, Query

from lib.readonly_pool import get_readonly_pool

logger = structlog.get_logger()

router = APIRouter()

SAMPLE_STATUS_MAP = {
    1: "待审核",
    2: "待发货",
    3: "已发货",
    4: "样品已寄回",
    5: "已关闭",
    6: "有补样商品",
}

ACTIVE_SAMPLE_STATUSES = [2, 3, 4, 6]

SH_TZ = ZoneInfo("Asia/Shanghai")
PERIOD_DAYS = {"7d": 7, "30d": 30, "90d": 90}


def _period_bounds(period: str) -> tuple[datetime, datetime]:
    now = datetime.now(SH_TZ)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "today":
        return today_start.replace(tzinfo=None), now.replace(tzinfo=None)
    if period == "yesterday":
        start = today_start - timedelta(days=1)
        return start.replace(tzinfo=None), today_start.replace(tzinfo=None)
    days = PERIOD_DAYS.get(period)
    if days is None:
        raise HTTPException(400, "period must be one of: today, yesterday, 7d, 30d, 90d")
    end = now.replace(tzinfo=None)
    return end - timedelta(days=days), end


def _parse_statuses(status: str) -> list[int] | None:
    if status == "all" or not status:
        return None
    parts = status.split(",")
    result = []
    for p in parts:
        try:
            v = int(p.strip())
            if v in SAMPLE_STATUS_MAP:
                result.append(v)
        except ValueError:
            raise HTTPException(400, f"invalid status: {p}")
    if not result:
        return None
    return result


async def _get_order_tables(pool, start_date: date, end_date: date) -> list[str]:
    candidates: set[str] = set()
    d = start_date.replace(day=1)
    end_month = end_date.replace(day=1)
    while d <= end_month:
        candidates.add(d.strftime("%Y%m"))
        if d.month == 12:
            d = d.replace(year=d.year + 1, month=1)
        else:
            d = d.replace(month=d.month + 1)

    rows = await pool.query(
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() "
        "AND TABLE_NAME LIKE %s",
        ("buyin_colonel_order_%",),
    )

    valid: list[str] = []
    for r in rows:
        t = r["TABLE_NAME"]
        m = re.match(r"^buyin_colonel_order_(\d{6})$", t)
        if m and m.group(1) in candidates:
            valid.append(t)
    return sorted(valid)


def _money_or_none(val):
    if val is None:
        return None
    return round(float(val), 2)


# ==================== 样品申请榜 ====================


@router.get("/insights/sample-products")
async def sample_products(
    period: str = "30d",
    category: str = "",
    status: str = "all",
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    status_list = _parse_statuses(status)
    start, end = _period_bounds(period)

    pool = await get_readonly_pool()
    params: list = [start, end]
    extra_where = ""
    if category:
        extra_where += " AND s.category_name = %s"
        params.append(category)
    if status_list is not None:
        placeholders = ",".join(["%s"] * len(status_list))
        extra_where += f" AND a.status IN ({placeholders})"
        params.extend(status_list)

    params.extend([limit, offset])

    sql = f"""
        SELECT
          a.seller_id,
          a.product_id,
          a.product_name,
          a.shop_name,
          s.category_name,
          COUNT(*) AS apply_count,
          COUNT(DISTINCT NULLIF(a.kol_id, 0)) AS distinct_kols,
          MAX(a.commission_rate) AS commission_rate,
          MAX(a.common_commission_rate) AS common_commission_rate
        FROM regimental_goods_apply a
        LEFT JOIN regimental_activity_seller s ON s.id = a.seller_id
        WHERE a.deleted = 0
          AND a.create_time >= %s
          AND a.create_time < %s
          {extra_where}
        GROUP BY a.seller_id, a.product_id, a.product_name, a.shop_name, s.category_name
        ORDER BY apply_count DESC
        LIMIT %s OFFSET %s
    """

    rows = await pool.query(sql, tuple(params))

    return [
        {
            "seller_id": r["seller_id"],
            "product_id": r["product_id"],
            "product_name": r["product_name"],
            "shop_name": r["shop_name"],
            "category_name": r["category_name"] or "",
            "apply_count": int(r["apply_count"]),
            "distinct_kols": int(r["distinct_kols"]),
            "commission_rate": _money_or_none(r["commission_rate"]),
            "common_commission_rate": _money_or_none(r["common_commission_rate"]),
        }
        for r in rows
    ]


@router.get("/insights/sample-categories")
async def sample_categories(
    period: str = "30d",
    status: str = "all",
):
    status_list = _parse_statuses(status)
    start, end = _period_bounds(period)

    pool = await get_readonly_pool()
    params: list = [start, end]
    extra_where = ""
    if status_list is not None:
        placeholders = ",".join(["%s"] * len(status_list))
        extra_where += f" AND a.status IN ({placeholders})"
        params.extend(status_list)

    sql = f"""
        SELECT
          s.category_name,
          COUNT(*) AS apply_count,
          COUNT(DISTINCT NULLIF(a.kol_id, 0)) AS distinct_kols,
          COUNT(DISTINCT a.seller_id) AS product_count
        FROM regimental_goods_apply a
        LEFT JOIN regimental_activity_seller s ON s.id = a.seller_id
        WHERE a.deleted = 0
          AND a.create_time >= %s
          AND a.create_time < %s
          {extra_where}
        GROUP BY s.category_name
        ORDER BY apply_count DESC
        LIMIT 50
    """

    rows = await pool.query(sql, tuple(params))

    return [
        {
            "category_name": r["category_name"] or "(无类目)",
            "apply_count": int(r["apply_count"]),
            "distinct_kols": int(r["distinct_kols"]),
            "product_count": int(r["product_count"]),
        }
        for r in rows
    ]


# ==================== 出单推荐榜 ====================


def _build_sales_union(
    tables: list[str],
    start: datetime,
    end: datetime,
) -> tuple[str, list]:
    parts = []
    params: list = []
    for t in tables:
        parts.append(f"""
            SELECT seller_id, product_id, product_name, shop_name,
                   author_buyin_id, item_num, total_pay_amount, flow_point
            FROM `{t}`
            WHERE deleted = 0
              AND pay_success_time >= %s
              AND pay_success_time < %s
              AND flow_point IN ('PAY_SUCC', 'REFUND')
        """)
        params.extend([start, end])

    union_sql = " UNION ALL ".join(parts)
    return union_sql, params


_GROUP_FIELDS_CATEGORY = "s.category_name"
_GROUP_BY_CATEGORY = "s.category_name"

_GROUP_FIELDS_PRODUCT = """
    u.seller_id,
    u.product_id,
    u.product_name,
    u.shop_name,
    s.category_name
"""
_GROUP_BY_PRODUCT = "u.seller_id, u.product_id, u.product_name, u.shop_name, s.category_name"

_METRICS_SQL = """
    SUM(CASE WHEN u.flow_point = 'PAY_SUCC' THEN u.item_num ELSE 0 END) AS pay_items,
    SUM(CASE WHEN u.flow_point = 'REFUND' THEN u.item_num ELSE 0 END) AS refund_items,
    (SUM(CASE WHEN u.flow_point = 'PAY_SUCC' THEN u.item_num ELSE 0 END)
     - SUM(CASE WHEN u.flow_point = 'REFUND' THEN u.item_num ELSE 0 END))
    AS net_items,
    ROUND(SUM(CASE WHEN u.flow_point = 'PAY_SUCC' THEN u.total_pay_amount ELSE 0 END) / 100, 2) AS pay_amount,
    ROUND(SUM(CASE WHEN u.flow_point = 'REFUND' THEN u.total_pay_amount ELSE 0 END) / 100, 2) AS refund_amount,
    COUNT(DISTINCT CASE WHEN u.flow_point = 'PAY_SUCC' THEN u.author_buyin_id END) AS daren_count
"""


def _serialize_sales_row(r: dict) -> dict:
    return {
        "category_name": r.get("category_name") or "",
        "pay_items": int(r.get("pay_items") or 0),
        "refund_items": int(r.get("refund_items") or 0),
        "net_items": int(r.get("net_items") or 0),
        "pay_amount": float(r.get("pay_amount") or 0),
        "refund_amount": float(r.get("refund_amount") or 0),
        "daren_count": int(r.get("daren_count") or 0),
    }


@router.get("/insights/sales-categories")
async def sales_categories(
    period: str = "30d",
):
    start, end = _period_bounds(period)

    pool = await get_readonly_pool()
    order_tables = await _get_order_tables(pool, start.date(), end.date())
    if not order_tables:
        return []

    union_sql, union_params = _build_sales_union(order_tables, start, end)

    sql = f"""
        SELECT {_GROUP_FIELDS_CATEGORY},
               {_METRICS_SQL},
               COUNT(DISTINCT u.seller_id) AS product_count
        FROM ({union_sql}) u
        LEFT JOIN regimental_activity_seller s ON s.id = u.seller_id
        GROUP BY {_GROUP_BY_CATEGORY}
        HAVING net_items > 0
        ORDER BY net_items DESC
        LIMIT 50
    """

    rows = await pool.query(sql, tuple(union_params))

    return [
        {**_serialize_sales_row(r), "product_count": int(r["product_count"] or 0)}
        for r in rows
    ]


@router.get("/insights/sales-products")
async def sales_products(
    category: str = Query(..., min_length=1),
    period: str = "30d",
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    start, end = _period_bounds(period)

    pool = await get_readonly_pool()
    order_tables = await _get_order_tables(pool, start.date(), end.date())
    if not order_tables:
        return []

    union_sql, union_params = _build_sales_union(order_tables, start, end)

    sql = f"""
        SELECT {_GROUP_FIELDS_PRODUCT},
               {_METRICS_SQL}
        FROM ({union_sql}) u
        LEFT JOIN regimental_activity_seller s ON s.id = u.seller_id
        WHERE s.category_name = %s
        GROUP BY {_GROUP_BY_PRODUCT}
        HAVING net_items > 0
        ORDER BY net_items DESC
        LIMIT %s OFFSET %s
    """

    params = list(union_params) + [category, limit, offset]

    rows = await pool.query(sql, tuple(params))

    return [
        {
            **_serialize_sales_row(r),
            "seller_id": r["seller_id"],
            "product_id": r["product_id"],
            "product_name": r["product_name"],
            "shop_name": r["shop_name"] or "",
        }
        for r in rows
    ]
