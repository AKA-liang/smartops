import os
import json
import asyncio
import aiomysql
import sys
import logging
from logging.handlers import RotatingFileHandler

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from dotenv import load_dotenv

load_dotenv()

import tools.search_internal
import tools.get_stats
import tools.generate_negotiation

import structlog
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# -- 日志轮转配置 --
_log_dir = os.path.join(os.path.dirname(__file__), "logs")
os.makedirs(_log_dir, exist_ok=True)
_log_path = os.path.join(_log_dir, "server.log")
_file_handler = RotatingFileHandler(
    _log_path,
    maxBytes=10 * 1024 * 1024,  # 10MB
    backupCount=7,
    encoding="utf-8",
)
_file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
_file_handler.setLevel(logging.INFO)

_console_handler = logging.StreamHandler()
_console_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
_console_handler.setLevel(logging.WARNING)  # console only shows warnings/errors

_root_logger = logging.getLogger()
_root_logger.setLevel(logging.INFO)
if not any(
    isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == os.path.abspath(_log_path)
    for h in _root_logger.handlers
):
    _root_logger.addHandler(_file_handler)
if not any(
    type(h) is logging.StreamHandler
    and h.level == logging.WARNING
    and getattr(getattr(h, "formatter", None), "_fmt", "") == "%(asctime)s %(levelname)s %(message)s"
    for h in _root_logger.handlers
):
    _root_logger.addHandler(_console_handler)

structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.dev.ConsoleRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

from routers.deps import init_deps, close_deps
from routers import chat, products, trends, daily_report, admin, censor, copywriter, script, match, insights, shops
from lib.readonly_pool import get_readonly_pool, close_readonly_pool
from lib.trend_collector import trend_collector_loop, clean_old_snapshots
from lib.report_generator import daily_report_scheduler

logger = structlog.get_logger()


async def lifespan(app: FastAPI):
    await init_deps()

    try:
        await get_readonly_pool()
    except Exception as e:
        logger.warning("readonly_db_unavailable", error=str(e))

    logger.info("server_started", read_mode="cloud_only")

    _bg_tasks = [
        asyncio.create_task(trend_collector_loop()),
        asyncio.create_task(daily_report_scheduler()),
        asyncio.create_task(clean_old_snapshots()),
    ]
    yield

    for task in _bg_tasks:
        task.cancel()
    await asyncio.gather(*_bg_tasks, return_exceptions=True)

    from lib.llm_client import LLMClient
    await LLMClient().close()
    try:
        await close_readonly_pool()
    except Exception as e:
        logger.warning("readonly_pool_close_failed", error=str(e)[:100])
    await close_deps()
    logger.info("server_stopped")


app = FastAPI(title="SmartOps", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_handler(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        from fastapi.exception_handlers import http_exception_handler
        return await http_exception_handler(request, exc)
    return JSONResponse(content={"error": str(exc)[:200], "code": 500, "path": request.url.path}, status_code=500)


from fastapi.exceptions import RequestValidationError

@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(content={"error": str(exc)[:200], "code": 422, "path": request.url.path}, status_code=422)


app.include_router(chat.router)
app.include_router(products.router)
app.include_router(trends.router)
app.include_router(daily_report.router)
app.include_router(admin.router)
app.include_router(censor.router)
app.include_router(copywriter.router)
app.include_router(script.router)
app.include_router(match.router)
app.include_router(insights.router)
app.include_router(shops.router)


@app.get("/health")
async def health():
    import os as _os
    from pymilvus import MilvusClient as PymilvusClient

    checks: dict[str, str] = {}

    def _check_milvus():
        host = _os.environ.get("MILVUS_HOST", "127.0.0.1")
        port = int(_os.environ.get("MILVUS_PORT", "19530"))
        collection = _os.environ.get("MILVUS_PRODUCTS_COLLECTION", "products")
        c = PymilvusClient(uri=f"http://{host}:{port}", timeout=10)
        c.get_collection_stats(collection)

    try:
        pool = await get_readonly_pool()
        await pool.query_one("SELECT 1")
        checks["source_db"] = "ok"
    except Exception as e:
        checks["source_db"] = f"error: {str(e)[:60]}"

    try:
        await asyncio.wait_for(asyncio.to_thread(_check_milvus), timeout=5)
        checks["milvus"] = "ok"
    except asyncio.TimeoutError:
        checks["milvus"] = "timeout"
    except Exception as e:
        checks["milvus"] = f"error: {str(e)[:60]}"

    try:
        from routers.deps import get_redis
        await get_redis().ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {str(e)[:60]}"

    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    return {"status": status, "checks": checks}


@app.get("/report/{filename}")
async def get_report(filename: str):
    """Serve saved search reports."""
    import os as _os
    from fastapi.responses import FileResponse

    safe_name = _os.path.basename(filename)
    if safe_name != filename:
        return JSONResponse({"error": "Invalid filename"}, status_code=400)

    report_dir = _os.path.join(_os.path.dirname(__file__), "data", "reports")
    filepath = _os.path.join(report_dir, safe_name)

    if not _os.path.exists(filepath):
        return JSONResponse({"error": "Report not found"}, status_code=404)

    if safe_name.endswith(".json"):
        return FileResponse(filepath, media_type="application/json")
    return FileResponse(filepath)


@app.get("/reports")
async def list_reports():
    """List all saved reports."""
    import os as _os

    report_dir = _os.path.join(_os.path.dirname(__file__), "data", "reports")
    if not _os.path.exists(report_dir):
        return {"reports": []}

    files = sorted(
        [_os.path.join("data", "reports", f) for f in _os.listdir(report_dir) if f.endswith(".json")],
        reverse=True
    )[:20]
    return {"reports": files, "count": len(files)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)
