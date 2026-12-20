"""Daily report generator — aggregates data into a structured daily report."""

import json
import asyncio
from datetime import datetime, date, timedelta
from math import log10
from typing import Any

try:
    import structlog
    logger = structlog.get_logger()
except ModuleNotFoundError:
    import logging

    class _FallbackLogger:
        def __init__(self):
            self._logger = logging.getLogger(__name__)

        def info(self, event: str, **kwargs):
            self._logger.info("%s %s", event, kwargs)

        def warning(self, event: str, **kwargs):
            self._logger.warning("%s %s", event, kwargs)

        def error(self, event: str, **kwargs):
            self._logger.error("%s %s", event, kwargs)

    logger = _FallbackLogger()


def _safe_json_loads(raw: Any, fallback: Any):
    if raw is None:
        return fallback
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return fallback


def _money_or_none(value: Any):
    return round(float(value), 2) if value is not None else None


def _serialize_product_row(row: dict[str, Any]) -> dict[str, Any]:
    platform_id = str(row.get("product_id") or row.get("id") or "")
    return {
        "id": platform_id,
        "productId": platform_id,
        "sourceRowId": int(row.get("source_row_id") or row.get("id") or 0),
        "name": str(row.get("product_name") or "")[:60],
        "category": row.get("category_name") or "",
        "product_img": row.get("product_img") or "",
        "shop_name": row.get("shop_name") or "",
        "dsr": float(row.get("dsr") or 0),
        "sales": int(row.get("sales") or 0),
        "price": _money_or_none(row.get("price")),
        "commission": _money_or_none(row.get("commission")),
    }


async def _build_category_products_snapshot(repo, categories: list[dict[str, Any]]) -> dict[str, Any]:
    names: list[str] = []
    seen: set[str] = set()
    for row in categories:
        name = str(row.get("category") or row.get("categoryName") or "").strip()
        if name and name not in seen:
            seen.add(name)
            names.append(name)

    snapshot: dict[str, Any] = {"version": 1, "categories": {}}
    sales_sql = """
        SELECT id AS source_row_id, product_id, product_name, category_name, product_img, shop_name, dsr, sales,
               COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price,
               CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2))/100 as commission
        FROM regimental_activity_seller
        WHERE deleted=0 AND product_online=1 AND category_name = %s
        ORDER BY sales DESC
        LIMIT 10
    """
    commission_sql = """
        SELECT id AS source_row_id, product_id, product_name, category_name, product_img, shop_name, dsr, sales,
               COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price,
               CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2))/100 as commission
        FROM regimental_activity_seller
        WHERE deleted=0 AND product_online=1 AND sales>=50 AND category_name = %s
        ORDER BY CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2)) DESC, sales DESC
        LIMIT 10
    """

    if not names:
        result = await repo.query(
            "SELECT DISTINCT category_name FROM regimental_activity_seller "
            "WHERE deleted=0 AND product_online=1 AND category_name <> '' "
            "ORDER BY category_name LIMIT 100"
        )
        names = [str(r.get("category_name") or "").strip() for r in result.rows]
    for name in names:
        if not name:
            continue
        sales_rows = (await repo.query(sales_sql, (name,))).rows
        commission_rows = (await repo.query(commission_sql, (name,))).rows
        snapshot["categories"][name] = {
            "sales": [_serialize_product_row(r) for r in sales_rows],
            "commission": [_serialize_product_row(r) for r in commission_rows],
        }
    return snapshot


def _format_delta(value: int | float) -> str:
    sign = "+" if value >= 0 else ""
    if isinstance(value, float):
        return f"{sign}{value:.1f}"
    return f"{sign}{value:,}"


def _category_score(row: dict[str, Any]) -> int:
    product_count = max(int(row.get("product_count") or row.get("productCount") or 0), 0)
    avg_commission = max(float(row.get("avg_commission") or row.get("avgCommission") or 0), 0)
    avg_sales = max(float(row.get("avg_sales") or row.get("avgSales30d") or 0), 0)
    new_1h = max(int(row.get("new_1h") or row.get("newProducts1h") or 0), 0)
    score = avg_commission * 1.8 + min(log10(product_count + 1) * 12, 36) + min(avg_sales / 120, 18) + min(new_1h * 4, 18)
    return max(0, min(100, round(score)))


def _category_tags(row: dict[str, Any]) -> list[str]:
    tags: list[str] = []
    avg_commission = float(row.get("avg_commission") or row.get("avgCommission") or 0)
    avg_sales = float(row.get("avg_sales") or row.get("avgSales30d") or 0)
    new_1h = int(row.get("new_1h") or row.get("newProducts1h") or 0)
    if avg_commission >= 20:
        tags.append("高佣")
    if new_1h >= 5:
        tags.append("上新快")
    if avg_sales >= 100:
        tags.append("销量强")
    return tags or ["稳定"]


def build_rule_daily_report(
    report: dict[str, Any],
    previous_report: dict[str, Any] | None = None,
    categories: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build deterministic report insights from known facts only."""
    categories = categories or []
    top_sales = list(report.get("top_sales") or [])
    top_commission = list(report.get("top_commission") or [])
    prev_sales = list((previous_report or {}).get("top_sales") or [])
    prev_commission = list((previous_report or {}).get("top_commission") or [])

    anomalies: list[dict[str, Any]] = []
    action_items: list[dict[str, Any]] = []

    prev_sales_rank = {p.get("id"): i for i, p in enumerate(prev_sales) if p.get("id") is not None}
    current_sales_ids = {p.get("id") for p in top_sales}
    for idx, product in enumerate(top_sales):
        product_id = product.get("id")
        name = str(product.get("name") or "未命名商品")[:24]
        if product_id in prev_sales_rank:
            prev_idx = prev_sales_rank[product_id]
            if idx - prev_idx >= 3:
                anomalies.append({
                    "type": "排名骤降",
                    "text": f'"{name}" 销量排名从第 {prev_idx + 1} 降到第 {idx + 1}',
                    "level": "red",
                    "productId": product_id,
                })
        elif prev_sales:
            anomalies.append({
                "type": "新晋入榜",
                "text": f'"{name}" 新进入销量 TOP 10',
                "level": "amber",
                "productId": product_id,
            })

    for product in prev_sales:
        product_id = product.get("id")
        if product_id not in current_sales_ids:
            anomalies.append({
                "type": "掉出榜单",
                "text": f'"{str(product.get("name") or "未命名商品")[:24]}" 掉出销量 TOP 10',
                "level": "red",
                "productId": product_id,
            })

    prev_commission_map = {p.get("id"): p for p in prev_commission if p.get("id") is not None}
    for product in top_commission:
        prev = prev_commission_map.get(product.get("id"))
        if not prev:
            continue
        delta = float(product.get("commission") or 0) - float(prev.get("commission") or 0)
        if abs(delta) >= 3:
            anomalies.append({
                "type": "佣金异动",
                "text": f'"{str(product.get("name") or "未命名商品")[:24]}" 佣金 {_format_delta(delta)} 个点',
                "level": "amber",
                "productId": product.get("id"),
            })

    enriched_categories: list[dict[str, Any]] = []
    for row in categories:
        enriched = {
            "category": row.get("category") or row.get("categoryName") or "",
            "product_count": int(row.get("product_count") or row.get("productCount") or 0),
            "avg_price": float(row.get("avg_price") or row.get("avgPrice") or 0),
            "avg_commission": float(row.get("avg_commission") or row.get("avgCommission") or 0),
            "avg_sales": float(row.get("avg_sales") or row.get("avgSales30d") or 0),
            "new_1h": int(row.get("new_1h") or row.get("newProducts1h") or 0),
        }
        enriched["opportunity_score"] = _category_score(enriched)
        enriched["tags"] = _category_tags(enriched)
        enriched_categories.append(enriched)

    enriched_categories.sort(key=lambda c: (c["opportunity_score"], c["new_1h"], c["avg_commission"]), reverse=True)

    if enriched_categories:
        best = enriched_categories[0]
        action_items.append({
            "type": "category_opportunity",
            "title": f"优先看 {best['category']}",
            "reason": f"机会分 {best['opportunity_score']}，{', '.join(best['tags'])}",
            "priority": "high" if best["opportunity_score"] >= 70 else "medium",
            "category": best["category"],
        })

    if top_commission:
        product = top_commission[0]
        action_items.append({
            "type": "high_commission_product",
            "title": "跟进高佣商品",
            "reason": f"{str(product.get('name') or '')[:28]}，佣金 {product.get('commission', 0)}%，销量 {int(product.get('sales') or 0):,}",
            "priority": "high",
            "productId": product.get("id"),
            "category": product.get("category"),
        })

    if top_sales:
        product = top_sales[0]
        action_items.append({
            "type": "top_sales_product",
            "title": "复核销量榜首",
            "reason": f"{str(product.get('name') or '')[:28]}，销量 {int(product.get('sales') or 0):,}",
            "priority": "medium",
            "productId": product.get("id"),
            "category": product.get("category"),
        })

    for item in anomalies[:2]:
        action_items.append({
            "type": "risk_check",
            "title": item["type"],
            "reason": item["text"],
            "priority": "high" if item["level"] == "red" else "medium",
            "productId": item.get("productId"),
        })

    total_delta = None
    new_delta = None
    commission_delta = None
    if previous_report:
        total_delta = int(report.get("total_online") or 0) - int(previous_report.get("total_online") or 0)
        new_delta = int(report.get("new_products") or 0) - int(previous_report.get("new_products") or 0)
        commission_delta = float(report.get("avg_commission") or 0) - float(previous_report.get("avg_commission") or 0)

    headline_parts = []
    if total_delta is not None:
        headline_parts.append(f"在线商品 {_format_delta(total_delta)}")
    headline_parts.append(f"新增 {int(report.get('new_products') or 0):,}")
    if enriched_categories:
        headline_parts.append(f"{enriched_categories[0]['category']} 机会最高")

    risk_level = "high" if any(a["level"] == "red" for a in anomalies) else ("medium" if anomalies else "low")
    bullets = [
        f"当前在线商品 {int(report.get('total_online') or 0):,}，平均佣金 {float(report.get('avg_commission') or 0):.2f}%。",
        f"销量榜和高佣榜各保留 TOP {len(top_sales)} / {len(top_commission)} 个商品，可直接进入选品池跟进。",
    ]
    if new_delta is not None:
        bullets.append(f"新增商品较上一期 {_format_delta(new_delta)}，平均佣金变化 {_format_delta(commission_delta or 0)} 个点。")
    if anomalies:
        bullets.append(f"发现 {len(anomalies)} 条需要复核的榜单或佣金异动。")

    insight_summary = {
        "headline": "，".join(headline_parts) or "今日选品日报已生成",
        "summary": "建议先处理高优先级行动项，再查看类目机会和商品榜单。",
        "bullets": bullets[:4],
        "riskLevel": risk_level,
    }

    return {
        "insight_summary": insight_summary,
        "action_items": action_items[:6],
        "anomalies": anomalies[:10],
        "category_growth": enriched_categories[:20],
    }


def _extract_json_object(text: str) -> dict[str, Any] | None:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


async def polish_insight_summary(rule_summary: dict[str, Any], action_items: list[dict[str, Any]]) -> dict[str, Any]:
    """Use LLM for wording only; fall back to deterministic text on any failure."""
    try:
        from lib.llm_client import LLMClient

        messages = [
            {
                "role": "system",
                "content": (
                    "你是电商选品运营助手。只允许改写用户提供的事实，不要新增数据。"
                    "输出 JSON：headline:string, summary:string, bullets:string[], riskLevel:low|medium|high。"
                    "语言简洁，适合团队晨会。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps({
                    "ruleSummary": rule_summary,
                    "actionItems": action_items,
                }, ensure_ascii=False),
            },
        ]
        chunks: list[str] = []
        async for chunk in LLMClient().chat_stream(messages=messages, tools=None, scenario="summary", max_tokens=700):
            if chunk["type"] in ("token", "done") and chunk.get("content"):
                chunks.append(chunk["content"])
            elif chunk["type"] == "error":
                return rule_summary
        parsed = _extract_json_object("".join(chunks))
        if not parsed:
            return rule_summary
        bullets = parsed.get("bullets")
        return {
            "headline": str(parsed.get("headline") or rule_summary["headline"])[:120],
            "summary": str(parsed.get("summary") or rule_summary["summary"])[:240],
            "bullets": [str(b)[:160] for b in bullets[:4]] if isinstance(bullets, list) else rule_summary["bullets"],
            "riskLevel": parsed.get("riskLevel") if parsed.get("riskLevel") in ("low", "medium", "high") else rule_summary["riskLevel"],
        }
    except Exception as e:
        logger.warning("daily_report_llm_polish_failed", error=str(e)[:200])
        return rule_summary


async def generate_daily_report():
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    logger.info("daily_report_start", date=yesterday)

    from lib.product_read_repo import get_product_read_repo

    new_cnt = 0
    total_cnt = 0
    avg_commission = 0.0
    top_sales_list = []
    top_comm_list = []
    category_rows: list[dict[str, Any]] = []
    category_products_snapshot: dict[str, Any] = {"version": 1, "categories": {}}

    try:
        repo = get_product_read_repo()
        rows = (await repo.query(
            "SELECT COUNT(*) as cnt FROM regimental_activity_seller "
            "WHERE deleted=0 AND create_time >= %s AND create_time < %s",
            (f"{yesterday} 00:00:00", f"{yesterday} 23:59:59"),
        )).rows
        new_cnt = int(rows[0]["cnt"]) if rows else 0

        rows = (await repo.query(
            "SELECT COUNT(*) as cnt, AVG(CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2))/100) as avg_c "
            "FROM regimental_activity_seller WHERE deleted=0 AND product_online=1"
        )).rows
        if rows:
            total_cnt = int(rows[0]["cnt"])
            avg_commission = round(float(rows[0].get("avg_c", 0) or 0), 2)

        top_rows = (await repo.query(
            "SELECT id AS source_row_id, product_id, product_name, category_name, product_img, shop_name, dsr, sales, "
            "COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price "
            "FROM regimental_activity_seller "
            "WHERE deleted=0 AND product_online=1 "
            "ORDER BY sales DESC LIMIT 10"
        )).rows
        top_sales_list = [
            {"id": str(r.get("product_id") or ""), "productId": str(r.get("product_id") or ""),
             "sourceRowId": int(r.get("source_row_id") or 0),
             "name": r["product_name"][:60], "category": r["category_name"],
             "product_img": r.get("product_img", "") or "",
             "shop_name": r.get("shop_name", "") or "",
             "dsr": float(r.get("dsr", 0) or 0),
             "sales": int(r["sales"]), "price": round(float(r["price"] or 0), 2)}
            for r in top_rows
        ]

        comm_rows = (await repo.query(
            "SELECT id AS source_row_id, product_id, product_name, category_name, product_img, shop_name, dsr, sales, "
            "CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2))/100 as comm, "
            "COALESCE(NULLIF(product_price, 0), lowest_price)/100 as price "
            "FROM regimental_activity_seller "
            "WHERE deleted=0 AND product_online=1 AND sales>=50 "
            "ORDER BY CAST(NULLIF(commission_rate, '') AS DECIMAL(12,2)) DESC, sales DESC LIMIT 10"
        )).rows
        top_comm_list = [
            {"id": str(r.get("product_id") or ""), "productId": str(r.get("product_id") or ""),
             "sourceRowId": int(r.get("source_row_id") or 0),
             "name": r["product_name"][:60], "category": r["category_name"],
             "product_img": r.get("product_img", "") or "",
             "shop_name": r.get("shop_name", "") or "",
             "dsr": float(r.get("dsr", 0) or 0),
             "sales": int(r["sales"]), "commission": round(float(r["comm"] or 0), 2),
             "price": round(float(r["price"] or 0), 2)}
            for r in comm_rows
        ]
    except Exception as e:
        logger.error("daily_report_cloud_query_failed", error=str(e)[:200])
        return False

    if total_cnt == 0:
        logger.warning("daily_report_skip", reason="total_cnt is 0, queries likely failed", date=yesterday)
        return False

    try:
        from lib.agent_pool import get_agent_pool
        agent_pool = await get_agent_pool()
        previous_report = None
        try:
            rows = await agent_pool.query(
                "SELECT * FROM DailyReport WHERE reportDate < %s ORDER BY reportDate DESC LIMIT 1",
                (yesterday,),
            )
            if rows:
                previous_report = {
                    "new_products": int(rows[0]["newProducts"]),
                    "total_online": int(rows[0]["totalOnline"]),
                    "avg_commission": float(rows[0]["avgCommission"] or 0),
                    "top_sales": _safe_json_loads(rows[0].get("topSales"), []),
                    "top_commission": _safe_json_loads(rows[0].get("topCommission"), []),
                }
        except Exception as e:
            logger.warning("daily_report_previous_load_failed", error=str(e)[:200])

        try:
            ts_rows = await agent_pool.query(
                "SELECT MAX(snapshotTime) as ts FROM TrendSnapshot WHERE DATE(snapshotTime) = %s",
                (yesterday,),
            )
            if ts_rows and ts_rows[0].get("ts"):
                category_rows = await agent_pool.query(
                    """SELECT categoryName, productCount, avgPrice, avgCommission, avgSales30d, newProducts1h
                       FROM TrendSnapshot WHERE snapshotTime = %s ORDER BY productCount DESC""",
                    (ts_rows[0]["ts"],),
                )
        except Exception as e:
            logger.warning("daily_report_categories_load_failed", error=str(e)[:200])

        try:
            category_products_snapshot = await _build_category_products_snapshot(repo, category_rows)
        except Exception as e:
            logger.warning("daily_report_category_products_snapshot_failed", error=str(e)[:200])

        facts = {
            "date": yesterday,
            "new_products": new_cnt,
            "total_online": total_cnt,
            "avg_commission": avg_commission,
            "top_sales": top_sales_list,
            "top_commission": top_comm_list,
        }
        derived = build_rule_daily_report(facts, previous_report, category_rows)
        insight_summary = await polish_insight_summary(derived["insight_summary"], derived["action_items"])

        await agent_pool.execute(
            """INSERT INTO DailyReport (reportDate, newProducts, totalOnline, avgCommission, topSales, topCommission, categoryGrowth, anomalies, insightSummary, actionItems, categoryProducts)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE newProducts=VALUES(newProducts), totalOnline=VALUES(totalOnline),
               avgCommission=VALUES(avgCommission), topSales=VALUES(topSales), topCommission=VALUES(topCommission),
               categoryGrowth=VALUES(categoryGrowth), anomalies=VALUES(anomalies),
               insightSummary=VALUES(insightSummary), actionItems=VALUES(actionItems),
               categoryProducts=VALUES(categoryProducts), generatedAt=NOW()""",
            (yesterday, new_cnt, total_cnt, avg_commission,
             json.dumps(top_sales_list, ensure_ascii=False),
             json.dumps(top_comm_list, ensure_ascii=False),
             json.dumps(derived["category_growth"], ensure_ascii=False),
             json.dumps(derived["anomalies"], ensure_ascii=False),
             json.dumps(insight_summary, ensure_ascii=False),
             json.dumps(derived["action_items"], ensure_ascii=False),
             json.dumps(category_products_snapshot, ensure_ascii=False)),
        )
        logger.info("daily_report_done", date=yesterday, new=new_cnt, total=total_cnt)
        return True
    except Exception as e:
        logger.error("daily_report_write_failed", error=str(e)[:200])
        return False


async def daily_report_scheduler():
    logger.info("daily_report_scheduler_started")
    try:
        while True:
            now = datetime.now()
            target = now.replace(hour=8, minute=0, second=0, microsecond=0)
            if now >= target:
                target += timedelta(days=1)
            wait = (target - now).total_seconds()
            logger.info("daily_report_next_run", target=target.isoformat(), wait_seconds=int(wait))
            await asyncio.sleep(wait)
            while True:
                try:
                    ok = await generate_daily_report()
                except Exception as e:
                    ok = False
                    logger.error("daily_report_scheduler_error", error=str(e)[:200])
                if ok:
                    break
                retry_at = datetime.now() + timedelta(minutes=10)
                retry_deadline = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
                if retry_at > retry_deadline:
                    logger.warning("daily_report_retry_exhausted", retry_after=retry_at.isoformat())
                    break
                logger.info("daily_report_retry_scheduled", target=retry_at.isoformat())
                await asyncio.sleep((retry_at - datetime.now()).total_seconds())
    except asyncio.CancelledError:
        logger.info("daily_report_scheduler_stopped")
