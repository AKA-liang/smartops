import structlog
from lib.product_read_repo import ProductReadUnavailable, get_product_read_repo
from lib.rate_limiter import SearchCache, CacheTTL, RateLimiter
from lib.circuit_breaker import CircuitBreaker
from tools.registry import register

logger = structlog.get_logger()

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "description": "商品类目"},
        "keyword": {"type": "string", "description": "商品关键词"},
        "time_range": {
            "type": "string",
            "enum": ["7d", "30d", "90d", "all"],
            "default": "90d",
        },
    },
}


async def _handler(params: dict) -> dict:
    category = params.get("category")
    keyword = params.get("keyword")
    time_range = params.get("time_range", "90d")

    repo = get_product_read_repo()

    time_clause = {
        "7d": "AND create_time >= DATE_SUB(NOW(), INTERVAL 7 DAY)",
        "30d": "AND create_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)",
        "90d": "AND create_time >= DATE_SUB(NOW(), INTERVAL 90 DAY)",
        "all": "",
    }.get(time_range, "")

    conditions = ["1=1"]
    sql_params = []
    if category:
        conditions.append("category_name = %s")
        sql_params.append(category)
    if keyword:
        conditions.append("(product_name LIKE %s)")
        sql_params.append(f"%{keyword}%")

    sql = f"""
        SELECT
            COUNT(*) AS total_count,
            ROUND(AVG(product_price / 100), 2) AS avg_price,
            ROUND(MIN(product_price / 100), 2) AS min_price,
            ROUND(MAX(product_price / 100), 2) AS max_price,
            ROUND(AVG(ABS(CAST(IFNULL(NULLIF(commission_rate,''),'0') AS DECIMAL(10,2)))/10000), 3) AS avg_captain_commission,
            ROUND(AVG(ABS(CAST(IFNULL(NULLIF(common_commission_rate,''),'0') AS DECIMAL(10,2)))/10000), 3) AS avg_common_commission,
            ROUND(AVG(ABS(CAST(IFNULL(NULLIF(service_rate,''),'0') AS DECIMAL(10,2)))/10000), 3) AS avg_service_rate,
            COUNT(DISTINCT shop_name) AS supplier_count,
            SUM(CASE WHEN product_online = 1 THEN 1 ELSE 0 END) AS online_count,
            SUM(CASE WHEN product_online = 0 THEN 1 ELSE 0 END) AS offline_count,
            ROUND(AVG(sales), 0) AS avg_sales_30d,
            SUM(sales) AS total_sales_30d,
            ROUND(AVG(payment_num), 0) AS avg_payment_num,
            ROUND(AVG(payment_amount / 100), 2) AS avg_payment_amount,
            ROUND(AVG(settlement_amount / 100), 2) AS avg_settlement_amount,
            ROUND(AVG(cos_fee / 100), 2) AS avg_cost_price,
            ROUND(AVG(CAST(IFNULL(NULLIF(dsr,''),'0') AS DECIMAL(4,1))), 1) AS avg_shop_rating
        FROM regimental_activity_seller
        WHERE {' AND '.join(conditions)}
        {time_clause}
    """

    try:
        result = await repo.query_one(sql, tuple(sql_params))
    except ProductReadUnavailable as e:
        return {"success": False, "data": None, "error": str(e)[:200], "time_range": time_range}
    stats = result.first

    if stats:
        for key in [
            "avg_captain_commission", "avg_common_commission",
            "avg_service_rate", "avg_shop_rating",
        ]:
            if stats.get(key):
                stats[key] = round(float(stats[key]) * 100, 2)

        for key in [
            "avg_price", "min_price", "max_price",
            "avg_payment_amount", "avg_settlement_amount",
            "avg_cost_price",
        ]:
            if stats.get(key):
                stats[key] = round(float(stats[key]), 2)

    return {"success": True, "data": stats, "time_range": time_range, **result.metadata()}


register(
    name="get_product_stats",
    description="获取指定类目或关键词的商品统计数据：价格带、佣金率分布、供应商数量、销量趋势、商家评分等。",
    parameters=SCHEMA,
    handler=_handler,
)
