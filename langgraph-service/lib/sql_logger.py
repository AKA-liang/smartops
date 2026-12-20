"""SQL 查询日志 — 每个 SELECT/INSERT/UPDATE 自动记录"""
import time
import structlog
from lib.agent_pool import get_agent_pool

logger = structlog.get_logger()


async def log_sql(
    module: str,
    operation_type: str,
    table_name: str | None = None,
    query_preview: str | None = None,
    latency_ms: int = 0,
    row_count: int | None = None,
    success: bool = True,
    error_msg: str | None = None,
):
    try:
        pool = await get_agent_pool()
        await pool.execute(
            "INSERT INTO SqlQueryLog (module, operationType, tableName, queryPreview, latencyMs, rowCount, success, errorMsg, createdAt) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(3))",
            (module, operation_type, table_name, (query_preview or "")[:500], latency_ms, row_count, success, error_msg),
        )
    except Exception as e:
        logger.warning("sql_log_failed", error=str(e))


class SqlLogger:
    """异步上下文管理器：包装一次 SQL 操作，自动计耗时并写日志"""

    def __init__(self, module: str, operation: str, table: str | None = None, query: str | None = None):
        self._module = module
        self._operation = operation
        self._table = table
        self._query = query
        self._start = 0.0

    def __enter__(self):
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        latency_ms = int((time.perf_counter() - self._start) * 1000)
        asyncio = __import__("asyncio", fromlist=["ensure_future"])
        asyncio.ensure_future(
            log_sql(
                module=self._module,
                operation_type=self._operation,
                table_name=self._table,
                query_preview=self._query,
                latency_ms=latency_ms,
                success=exc_type is None,
                error_msg=str(exc_val) if exc_val else None,
            )
        )
        return False  # don't suppress exception
