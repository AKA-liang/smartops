"""模块调用日志 — LangGraph 工具调用前后钩子"""
import time
import json
import structlog
from lib.agent_pool import get_agent_pool

logger = structlog.get_logger()


async def log_activity(
    user_id: str,
    module: str,
    action: str,
    detail: str = "",
):
    try:
        pool = await get_agent_pool()
        uid = int(user_id) if user_id and user_id.isdigit() else None
        await pool.execute(
            "INSERT INTO UserActivityLog (userId, module, action, detail, createdAt) VALUES (%s, %s, %s, %s, NOW(3))",
            (uid, module, action, detail[:500]),
        )
    except Exception as e:
        logger.warning("activity_log_failed", error=str(e))


async def log_module_call(
    user_id: str | None,
    module: str,
    action: str,
    tool_name: str | None = None,
    input_preview: str | None = None,
    output_preview: str | None = None,
    latency_ms: int | None = None,
    success: bool = True,
    error_msg: str | None = None,
):
    try:
        pool = await get_agent_pool()
        uid = int(user_id) if user_id and user_id.isdigit() else None
        await pool.execute(
            "INSERT INTO ModuleCallLog (userId, module, action, toolName, inputPreview, outputPreview, latencyMs, success, errorMsg, createdAt) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(3))",
            (uid, module, action, tool_name, (input_preview or "")[:500], (output_preview or "")[:500], latency_ms, success, error_msg),
        )
    except Exception as e:
        logger.warning("module_log_failed", error=str(e))


class ModuleLogger:
    """异步上下文管理器：包装一次模块调用，自动写日志"""

    def __init__(self, user_id: str, module: str, action: str, tool_name: str | None = None, input_data: dict | None = None):
        self._user_id = user_id
        self._module = module
        self._action = action
        self._tool_name = tool_name
        self._input = json.dumps(input_data, ensure_ascii=False) if input_data else None
        self._start = 0.0

    def __enter__(self):
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        latency_ms = int((time.perf_counter() - self._start) * 1000)
        asyncio = __import__("asyncio", fromlist=["ensure_future"])
        asyncio.ensure_future(
            log_module_call(
                user_id=self._user_id,
                module=self._module,
                action=self._action,
                tool_name=self._tool_name,
                input_preview=(self._input or "")[:500],
                latency_ms=latency_ms,
                success=exc_type is None,
                error_msg=str(exc_val) if exc_val else None,
            )
        )
        return False
