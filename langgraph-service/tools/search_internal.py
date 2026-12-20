import json
import asyncio
import structlog
from lib.llm_client import LLMClient
from lib.milvus_client import MilvusClient, MilvusQueryBuilder
from lib.product_read_repo import ProductReadUnavailable, get_product_read_repo
from lib.rate_limiter import SearchCache, CacheTTL
from tools.registry import register

logger = structlog.get_logger()
_llm = LLMClient()
_milvus = MilvusClient()

SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "上架商品自然语言描述或关键词"},
        "category": {"type": "string", "description": "上架商品类目"},
        "status": {
            "type": "string",
            "enum": ["上架", "下架", "删除", "全部"],
            "default": "全部",
        },
        "min_price": {"type": "number", "description": "最低价格（元）"},
        "max_price": {"type": "number", "description": "最高价格（元）"},
        "top_k": {"type": "integer", "default": 5, "description": "返回条数上限"},
    },
    "required": ["query"],
}

_FULL_SELECT = """
    SELECT
        id AS source_row_id,
        product_id,
        product_name,
        sub_product_name,
        category_name AS category,
        shop_name,
        CASE WHEN deleted = 1 THEN '删除' WHEN product_online = 1 THEN '上架' ELSE '下架' END AS status,
        product_price / 100 AS price,
        highest_price / 100 AS highest_price,
        lowest_price / 100 AS lowest_price,
        ABS(CAST(IFNULL(NULLIF(commission_rate, ''), '0') AS DECIMAL(10,2))) / 10000 AS captain_commission_rate,
        ABS(CAST(IFNULL(NULLIF(common_commission_rate, ''), '0') AS DECIMAL(10,2))) / 10000 AS common_commission_rate,
        ABS(CAST(IFNULL(NULLIF(service_rate, ''), '0') AS DECIMAL(10,2))) / 10000 AS service_rate,
        sales AS sales_volume_30d,
        dsr AS shop_rating,
        logistics_info,
        promotion_step AS spec_info,
        promotion_price,
        free_sample_condition,
        create_time AS shelf_time,
        shop_phone,
        cos_fee / 100 AS cost_price,
        payment_num,
        payment_amount / 100 AS payment_amount,
        settlement_num,
        settlement_amount / 100 AS settlement_amount,
        product_stock_num AS stock
"""

_STATUS_ALL = {"", "全部", "all"}
_STATUS_ONLINE = {"上架", "online"}
_STATUS_OFFLINE = {"下架", "offline"}
_STATUS_DELETED = {"删除", "deleted"}


def _status_filter_sql(status: str | None) -> tuple[str | None, list[int]]:
    if not status or status in _STATUS_ALL:
        return None, []
    if status in _STATUS_ONLINE:
        return "deleted = 0 AND product_online = %s", [1]
    if status in _STATUS_OFFLINE:
        return "deleted = 0 AND product_online = %s", [0]
    if status in _STATUS_DELETED:
        return "deleted = %s", [1]
    return None, []


async def _handler(params: dict) -> dict:
    """Enhanced search: Milvus semantic -> SQL fetch -> shelf_time top100 -> composite score top20 -> report."""
    import os as _os, json as _json
    from datetime import datetime as _dt

    query = params["query"]
    category = params.get("category")
    status = params.get("status", "全部")
    min_price = params.get("min_price")
    max_price = params.get("max_price")
    top_k = params.get("top_k", 5)

    query_vec = (await _llm.embedding([query]))[0]

    # === Phase 1: Milvus semantic search (fast ANN) ===
    milvus_expr = MilvusQueryBuilder.for_search(category, status, min_price, max_price)
    milvus_hits = await _milvus.search(query_vec, top_k=200, expr=milvus_expr)

    SIM_THRESHOLD = 0.6
    qualified_ids = []
    for hit in milvus_hits:
        dist = hit.get("distance", 0)
        if dist >= SIM_THRESHOLD:
            source_row_id = hit.get("source_row_id")
            if source_row_id:
                qualified_ids.append((int(source_row_id), dist))

    if not qualified_ids:
        return {"success": True, "data": [], "total": 0, "online_count": 0,
                "offline_filtered": 0, "message": "No products above similarity threshold"}

    # === Phase 2: SQL fetch full details by source row ID (primary key, instant) ===
    repo = get_product_read_repo()
    sim_map = {}
    source_row_ids = []
    seen_source_rows = set()
    for source_row_id, dist in qualified_ids[:200]:
        if source_row_id in seen_source_rows:
            continue
        seen_source_rows.add(source_row_id)
        source_row_ids.append(source_row_id)
        sim_map[source_row_id] = dist

    ids_tuple = tuple(source_row_ids)
    placeholders = ','.join(['%s'] * len(ids_tuple))

    sql_where = [f"id IN ({placeholders})"]
    sql_params = list(ids_tuple)

    status_clause, status_params = _status_filter_sql(status)
    if status_clause:
        sql_where.append(status_clause)
        sql_params.extend(status_params)
    if min_price is not None:
        sql_where.append("COALESCE(NULLIF(product_price,0), lowest_price, highest_price) / 100 >= %s")
        sql_params.append(min_price)
    if max_price is not None:
        sql_where.append("COALESCE(NULLIF(product_price,0), lowest_price, highest_price) / 100 <= %s")
        sql_params.append(max_price)

    where_clause = " AND ".join(sql_where)
    sql = f"{_FULL_SELECT} FROM regimental_activity_seller WHERE {where_clause}"
    try:
        sql_result = await repo.query(sql, tuple(sql_params))
    except ProductReadUnavailable as e:
        return {"success": False, "data": None, "error": str(e)[:200]}
    mysql_rows = sql_result.rows

    # Merge similarity scores by exact source row id.
    for row in mysql_rows:
        row["_similarity"] = sim_map.get(int(row.get("source_row_id") or 0), 0)

    status_counts = {
        "online": sum(1 for r in mysql_rows if r.get("status") == "上架"),
        "offline": sum(1 for r in mysql_rows if r.get("status") == "下架"),
        "deleted": sum(1 for r in mysql_rows if r.get("status") == "删除"),
    }

    # === Phase 3: Sort by shelf_time DESC -> top 100 ===
    mysql_rows.sort(key=lambda x: str(x.get("shelf_time", "")), reverse=True)
    recent_100 = mysql_rows[:100]

    # === Phase 4: Composite multi-factor scoring ===
    scored = _composite_score(recent_100)
    top_20 = scored[:20]

    # === Phase 5: Save report ===
    report_dir = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "data", "reports")
    _os.makedirs(report_dir, exist_ok=True)
    ts = _dt.now().strftime("%Y%m%d_%H%M%S")
    report_file = f"search_{ts}.json"
    report_path = _os.path.join(report_dir, report_file)

    report = {
        "query": query,
        "timestamp": _dt.now().isoformat(),
        "total_candidates": len(qualified_ids),
        "status_counts": status_counts,
        "threshold": SIM_THRESHOLD,
        "scoring_weights": {
            "sales_30d": 0.30, "commission_rate": 0.25, "shop_rating": 0.15,
            "price_competitiveness": 0.15, "recency": 0.10, "base": 0.05
        },
        "top_20": _sanitize_for_report(top_20),
    }
    with open(report_path, "w", encoding="utf-8") as f:
        _json.dump(report, f, ensure_ascii=False, indent=2, default=str)

    top_5 = _sanitize_for_report(top_20[:5])
    return {
        "success": True,
        "data": top_5,
        "total_candidates": len(qualified_ids),
        "online_count": status_counts["online"],
        "offline_filtered": 0,
        "status_counts": status_counts,
        "report_file": report_file,
        "report_url": f"/report/{report_file}",
        "message": f"Milvus {len(qualified_ids)} candidates. Scored top 20 across all statuses, showing 5. Report: {report_file}",
        **sql_result.metadata(),
    }


def _to_f(val) -> float:
    if val is None: return 0.0
    try: return float(val)
    except (ValueError, TypeError): return 0.0


def _composite_score(items: list[dict]) -> list[dict]:
    if not items: return items
    n = len(items)
    def _norm(vals, reverse=False):
        mn, mx = min(vals), max(vals)
        if mx == mn: return [0.5] * n
        result = [(v - mn) / (mx - mn) for v in vals]
        return [1 - r if reverse else r for r in result]

    sales = [_to_f(it.get("sales_volume_30d")) for it in items]
    commission = [_to_f(it.get("captain_commission_rate")) for it in items]
    common_comm = [_to_f(it.get("common_commission_rate")) for it in items]
    ratings = [_to_f(it.get("shop_rating")) for it in items]
    prices = [_to_f(it.get("price")) for it in items]

    ns = _norm(sales)
    nc = _norm(commission)
    ncc = _norm(common_comm)
    nr = _norm(ratings)
    np_inv = _norm(prices, reverse=True)

    for i, it in enumerate(items):
        score = (
            0.30 * ns[i] + 0.20 * nc[i] + 0.05 * ncc[i] +
            0.15 * nr[i] + 0.15 * np_inv[i] +
            0.10 * (1.0 - (i / max(n, 1)) * 0.5) + 0.05
        )
        it["_score"] = round(score, 4)
        it["_score_breakdown"] = {
            "sales_weight": round(0.30 * ns[i], 3),
            "commission_weight": round(0.20 * nc[i] + 0.05 * ncc[i], 3),
            "rating_weight": round(0.15 * nr[i], 3),
            "price_weight": round(0.15 * np_inv[i], 3),
            "recency_weight": round(0.10 * (1.0 - (i / max(n, 1)) * 0.5), 3),
            "base": 0.05,
        }
    items.sort(key=lambda x: x["_score"], reverse=True)
    return items


def _sanitize_for_report(items: list[dict]) -> list[dict]:
    result = []
    for it in items:
        clean = {}
        for k, v in it.items():
            if k.startswith("_"): continue
            if v is None:
                clean[k] = v
            elif isinstance(v, (str, list, dict, bool)):
                clean[k] = v
            else:
                clean[k] = _to_f(v)
        if "_score" in it:
            clean["score"] = _to_f(it["_score"])
            clean["score_breakdown"] = {sk: _to_f(sv) for sk, sv in it.get("_score_breakdown", {}).items()}
        result.append(clean)
    return result


register(
    name="search_internal_product",
    description="语义搜索公司内部商品数据库。Milvus语义匹配→上架时间排序Top100→综合评分(销量30%+佣金25%+评分15%+价格15%+新品10%)→Top20报告。返回Top5+报告链接。",
    parameters=SCHEMA,
    handler=_handler,
)
