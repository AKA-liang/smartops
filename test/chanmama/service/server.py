"""
FastAPI 服务入口 — 提供：
  - GET  /health             健康检查
  - POST /sync/product-rank  手动触发热销榜同步
  - GET  /sync/status        最近同步状态
  - GET  /api/products?date=&category=&sort=&page=&size=  查询热销商品

启动时自动注册定时任务：每天 5:00（北京时间）同步前一日品类热销榜。
"""
import os, sys
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, Query
from contextlib import asynccontextmanager
import sqlalchemy as sa

from .sync import CATEGORY_KEYWORDS, ChanmamaSyncService, beijing_iso, scheduler_status, start_scheduler, stop_scheduler
from .models import ProductRank, SyncLog

DB_URL = os.getenv("CHANMAMA_DB_URL", "mysql+pymysql://root:root_pass@mysql-readonly:3306/chanmama")

_svc: ChanmamaSyncService = None


def get_svc() -> ChanmamaSyncService:
    global _svc
    if _svc is None:
        _svc = ChanmamaSyncService(db_url=DB_URL)
        _svc.init_db()
    return _svc


def create_app() -> FastAPI:
    app = FastAPI(title="蝉妈妈数据服务", version="0.2.0")

    @app.on_event("startup")
    async def _startup():
        svc = get_svc()
        svc.ensure_session_ready()
        start_scheduler(svc)
        svc.start_daily_pipeline_compensation_thread()

    @app.on_event("shutdown")
    async def _shutdown():
        stop_scheduler()

    @app.get("/health")
    async def health():
        return {"status": "ok", "timestamp": __import__("datetime").datetime.now().isoformat()}

    @app.post("/sync/product-rank")
    async def sync_product_rank(
        background_tasks: BackgroundTasks,
        target_date: date | None = Query(None, alias="date", description="补跑日期 YYYY-MM-DD"),
        only_missing: bool = Query(True, description="Only fill missing Top100 groups"),
    ):
        svc = get_svc()
        if svc.is_collector_running():
            return {"status": "running", "task": "product_rank", "reason": "collector task already running"}
        if svc.is_task_running("product_rank"):
            return {"status": "running", "task": "product_rank"}
        cooldown = svc.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "task": "product_rank", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        background_tasks.add_task(svc.sync_product_rank, target_date, only_missing=only_missing)
        return {"status": "accepted", "task": "product_rank", "date": target_date.isoformat() if target_date else None, "only_missing": only_missing}

    @app.post("/sync/daren")
    async def sync_daren(
        background_tasks: BackgroundTasks,
        target_date: date | None = Query(None, alias="date", description="榜单日期 YYYY-MM-DD"),
        keyword_limit: int | None = Query(None, ge=1, le=30),
        max_pages: int | None = Query(None, ge=1, le=10),
        page_size: int | None = Query(None, ge=1, le=100),
        author_type: str | None = Query(None),
        category_id: str | None = Query(None),
        sort_field: str | None = Query(None),
        sort_order: str | None = Query(None, pattern="^(asc|desc)$"),
    ):
        svc = get_svc()
        if svc.is_collector_running():
            return {"status": "running", "task": "daren", "reason": "collector task already running"}
        if svc.is_task_running("daren"):
            return {"status": "running", "task": "daren"}
        cooldown = svc.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "task": "daren", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        background_tasks.add_task(
            svc.sync_daren,
            target_date=target_date,
            keyword_limit=keyword_limit,
            max_pages=max_pages,
            page_size=page_size,
            author_type=author_type,
            category_id=category_id,
            sort_field=sort_field,
            sort_order=sort_order,
        )
        return {
            "status": "accepted",
            "task": "daren",
            "date": target_date.isoformat() if target_date else None,
            "keyword_limit": keyword_limit,
            "max_pages": max_pages,
            "page_size": page_size,
            "author_type": author_type,
            "category_id": category_id,
            "sort_field": sort_field,
            "sort_order": sort_order,
        }

    @app.post("/sync/aweme")
    async def sync_aweme(
        background_tasks: BackgroundTasks,
        target_date: date | None = Query(None, alias="date", description="榜单日期 YYYY-MM-DD"),
        keyword_limit: int | None = Query(None, ge=1, le=26),
        keyword_pages: int | None = Query(None, ge=1, le=10),
        product_limit: int | None = Query(None, ge=0, le=500),
        product_pages: int | None = Query(None, ge=1, le=10),
        page_size: int | None = Query(None, ge=1, le=100),
    ):
        svc = get_svc()
        if svc.is_collector_running():
            return {"status": "running", "task": "aweme", "reason": "collector task already running"}
        if svc.is_task_running("aweme"):
            return {"status": "running", "task": "aweme"}
        cooldown = svc.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "task": "aweme", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        background_tasks.add_task(
            svc.sync_aweme,
            target_date=target_date,
            keyword_limit=keyword_limit,
            keyword_pages=keyword_pages,
            product_limit=product_limit,
            product_pages=product_pages,
            page_size=page_size,
        )
        return {"status": "accepted", "task": "aweme", "date": target_date.isoformat() if target_date else None}

    @app.post("/sync/shop")
    async def sync_shop(
        background_tasks: BackgroundTasks,
        target_date: date | None = Query(None, alias="date", description="榜单日期 YYYY-MM-DD"),
        group_limit: int | None = Query(None, ge=1, le=26),
        pages: int | None = Query(None, ge=1, le=10),
        page_size: int | None = Query(None, ge=1, le=100),
    ):
        svc = get_svc()
        if svc.is_collector_running():
            return {"status": "running", "task": "shop", "reason": "collector task already running"}
        if svc.is_task_running("shop"):
            return {"status": "running", "task": "shop"}
        cooldown = svc.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "task": "shop", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        background_tasks.add_task(
            svc.sync_shop,
            target_date=target_date,
            group_limit=group_limit,
            pages=pages,
            page_size=page_size,
        )
        return {"status": "accepted", "task": "shop", "date": target_date.isoformat() if target_date else None}

    @app.post("/sync/live")
    async def sync_live(
        background_tasks: BackgroundTasks,
        target_date: date | None = Query(None, alias="date", description="榜单日期 YYYY-MM-DD"),
        group_limit: int | None = Query(None, ge=1, le=26),
        pages: int | None = Query(None, ge=1, le=10),
        page_size: int | None = Query(None, ge=1, le=100),
    ):
        svc = get_svc()
        if svc.is_collector_running():
            return {"status": "running", "task": "live", "reason": "collector task already running"}
        if svc.is_task_running("live"):
            return {"status": "running", "task": "live"}
        cooldown = svc.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "task": "live", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        background_tasks.add_task(
            svc.sync_live,
            target_date=target_date,
            group_limit=group_limit,
            pages=pages,
            page_size=page_size,
        )
        return {"status": "accepted", "task": "live", "date": target_date.isoformat() if target_date else None}

    @app.post("/sync/pipeline/run")
    async def sync_pipeline_run(
        background_tasks: BackgroundTasks,
        target_date: date | None = Query(None, alias="date", description="pipeline target date YYYY-MM-DD"),
        mode: str = Query("safe", pattern="^(safe|smoke)$"),
    ):
        svc = get_svc()
        if svc.is_collector_running():
            return {"status": "running", "task": "pipeline", "reason": "collector task already running"}
        if svc.is_task_running("pipeline"):
            return {"status": "running", "task": "pipeline"}
        cooldown = svc.get_cooldown_status()
        if cooldown.get("active"):
            return {"status": "skipped", "task": "pipeline", "reason": "rate_limit_cooldown", "cooldown": cooldown}
        background_tasks.add_task(
            svc.run_daily_pipeline,
            target_date=target_date,
            trigger_type="manual",
            mode=mode,
        )
        return {
            "status": "accepted",
            "task": "pipeline",
            "date": target_date.isoformat() if target_date else None,
            "mode": mode,
        }

    @app.get("/sync/pipeline/status")
    async def sync_pipeline_status():
        svc = get_svc()
        return {
            "status": "ok",
            "pipeline": svc.pipeline_status(),
            "coverage": svc.coverage_report(),
            "scheduler": scheduler_status(),
            "cooldown": svc.get_cooldown_status(),
        }

    @app.get("/sync/cooldown")
    async def sync_cooldown():
        svc = get_svc()
        return {"status": "ok", "cooldown": svc.get_cooldown_status()}

    @app.get("/sync/coverage")
    async def sync_coverage(target_date: date | None = Query(None, alias="date")):
        svc = get_svc()
        return {"status": "ok", "coverage": svc.coverage_report(target_date)}

    @app.get("/sync/logs")
    async def sync_logs(
        days: int = Query(7, ge=1, le=90),
        limit: int = Query(200, ge=1, le=500),
        task: str | None = Query(None),
        status: str | None = Query(None),
    ):
        svc = get_svc()
        since = datetime.now() - timedelta(days=days)
        with svc._session() as s:
            query = s.query(SyncLog).filter(SyncLog.started_at >= since)
            if task:
                query = query.filter(SyncLog.task == task)
            if status:
                query = query.filter(SyncLog.status == status)
            rows = query.order_by(SyncLog.id.desc()).limit(limit).all()
            logs = [
                {
                    "id": row.id,
                    "task": row.task,
                    "category": row.category,
                    "keyword": row.keyword,
                    "status": row.status,
                    "items_fetched": row.items_fetched,
                    "items_saved": row.items_saved,
                    "duration_ms": row.duration_ms,
                    "error_msg": row.error_msg,
                    "started_at": beijing_iso(row.started_at),
                    "finished_at": beijing_iso(row.finished_at),
                }
                for row in rows
            ]
        return {
            "status": "ok",
            "target_date": svc.daily_target_date().isoformat(),
            "logs": logs,
        }

    @app.get("/sync/status")
    async def sync_status(limit: int = Query(10, ge=1, le=50)):
        svc = get_svc()
        latest_product_rank_date = svc.latest_product_rank_date()
        latest_category_counts = svc.product_rank_category_counts(latest_product_rank_date) if latest_product_rank_date else {}
        target_date = svc.daily_target_date()
        target_coverage = svc.coverage_report(target_date)
        validation_date = svc.validation_target_date()
        validation_coverage = svc.coverage_report(validation_date)
        active_errors = (
            []
            if (
                target_coverage.get("complete")
                or target_coverage.get("finished_with_gaps")
                or not target_coverage.get("collection_started")
            )
            else svc.active_sync_errors(limit=5)
        )
        with svc._session() as s:
            stmt = sa.select(SyncLog).order_by(SyncLog.id.desc()).limit(limit)
            logs = []
            for log in s.execute(stmt).scalars():
                logs.append({
                    "id": log.id,
                    "task": log.task,
                    "category": log.category,
                    "keyword": log.keyword,
                    "status": log.status,
                    "items_fetched": log.items_fetched,
                    "items_saved": log.items_saved,
                    "duration_ms": log.duration_ms,
                    "error_msg": log.error_msg,
                    "started_at": beijing_iso(log.started_at),
                    "finished_at": beijing_iso(log.finished_at),
                })
        return {
            "status": "ok",
            "running": {
                "collector": svc.is_collector_running(),
                "product_rank": svc.is_task_running("product_rank"),
                "daren": svc.is_task_running("daren"),
                "aweme": svc.is_task_running("aweme"),
                "shop": svc.is_task_running("shop"),
                "live": svc.is_task_running("live"),
                "pipeline": svc.is_task_running("pipeline"),
            },
            "coverage": {
                "target_date": target_date.isoformat(),
                "validation_date": validation_date.isoformat(),
                "latest_product_rank_date": latest_product_rank_date.isoformat() if latest_product_rank_date else None,
                "latest_product_rank_groups": len(latest_category_counts),
                "expected_product_rank_groups": len(CATEGORY_KEYWORDS),
                "latest_product_rank_complete": (
                    svc.is_product_rank_date_complete(latest_product_rank_date) if latest_product_rank_date else False
                ),
                "missing_product_rank_dates": [d.isoformat() for d in svc.missing_product_rank_dates()],
                "target": target_coverage,
                "validation": validation_coverage,
            },
            "cooldown": svc.get_cooldown_status(),
            "session": svc.session_status(),
            "pipeline": svc.pipeline_status(),
            "scheduler": scheduler_status(),
            "active_errors": active_errors,
            "logs": logs,
        }

    @app.get("/api/products")
    async def list_products(
        date_str: str | None = Query(None, alias="date", description="日期 YYYYMMDD"),
        category: str | None = Query(None, description="品类"),
        sort: str = Query("day30_amount", description="排序字段"),
        page: int = Query(1, ge=1),
        size: int = Query(20, ge=1, le=100),
    ):
        svc = get_svc()
        if date_str is None:
            date_str = (date.today() - timedelta(days=1)).isoformat().replace("-", "")

        rank_date = date(
            year=int(date_str[:4]),
            month=int(date_str[4:6]),
            day=int(date_str[6:8]),
        )

        allowed_sorts = {
            "rank": ProductRank.rank,
            "day30_amount": ProductRank.day30_amount,
            "day30_volume": ProductRank.day30_volume,
            "day_amount": ProductRank.day_amount,
            "price": ProductRank.price,
            "total_sales": ProductRank.total_sales,
        }
        order_col = allowed_sorts.get(sort, ProductRank.day30_amount)

        with svc._session() as s:
            conditions = [ProductRank.rank_date == rank_date]
            if category:
                conditions.append(ProductRank.category == category)

            total = s.query(ProductRank).where(*conditions).count()

            rows = (
                s.query(ProductRank)
                .where(*conditions)
                .order_by(order_col.desc() if sort != "rank" else order_col.asc())
                .offset((page - 1) * size)
                .limit(size)
                .all()
            )

            items = []
            for r in rows:
                items.append({
                    "rank_date": r.rank_date.isoformat(),
                    "category": r.category,
                    "rank": r.rank,
                    "promotion_id": r.promotion_id,
                    "title": r.title,
                    "image_url": r.image_url,
                    "day30_amount": float(r.day30_amount),
                    "day30_volume": r.day30_volume,
                    "day_amount": float(r.day_amount),
                    "day_volume": r.day_volume,
                    "total_sales": r.total_sales,
                    "price": float(r.price),
                    "shop_name": r.shop_name,
                    "brand_name": r.brand_name,
                })

        return {
            "status": "ok",
            "date": date_str,
            "category": category,
            "total": total,
            "page": page,
            "size": size,
            "items": items,
        }

    return app


app = create_app()


def main():
    import uvicorn
    port = int(os.getenv("CHANMAMA_PORT", "8900"))
    uvicorn.run("service.server:app", host="127.0.0.1", port=port, reload=True)


if __name__ == "__main__":
    main()
