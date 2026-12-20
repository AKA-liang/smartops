import uuid
import structlog

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import AsyncGenerator

from routers.deps import get_rate_limiter, get_circuit_breaker
from lib.sse_utils import sse_error, sse_event, sse_response
from graph.builder import async_get_graph

logger = structlog.get_logger()

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    user_id: str = "anonymous"
    user_role: str = "purchaser"


def _message_to_sse(msg) -> str | None:
    """Convert a LangChain message to SSE event string using shared utilities."""
    if hasattr(msg, "type") and msg.type == "system":
        return None

    if hasattr(msg, "type") and msg.type == "ai":
        tool_calls = getattr(msg, "tool_calls", None)
        content = getattr(msg, "content", "")

        if tool_calls:
            tool_names = []
            for tc in tool_calls:
                if isinstance(tc, dict):
                    name = tc.get("name") or tc.get("function", {}).get("name", "?")
                    tool_names.append(name)
            sse = sse_event("tool_call", {"tools": tool_names})
            if content:
                sse += sse_event("token", {"content": content})
            return sse

        if content:
            return sse_event("token", {"content": content})
        return sse_event("token", {"content": ""})

    if hasattr(msg, "type") and msg.type == "tool":
        import re as _re3
        content = getattr(msg, "content", "") or ""
        images = _re3.findall(r"!\[.*?\]\((data:image/[^)]+)\)", content)
        sse = sse_event("status", {"node": "tools", "message": "ok"})
        for img in images:
            sse += sse_event("image", {"src": img})
        return sse

    if hasattr(msg, "type") and msg.type == "human":
        return None

    return None


async def _run_agent(req: ChatRequest, session_id: str) -> AsyncGenerator[str, None]:
    from langchain_core.messages import HumanMessage

    g = await async_get_graph()

    initial_state = {
        "messages": [HumanMessage(content=req.message)],
        "user_id": req.user_id,
        "user_role": req.user_role,
        "session_id": session_id,
        "circuit_breaker_open": False,
    }
    config = {"configurable": {"thread_id": session_id}}
    seen_count = 0

    async for event in g.astream(initial_state, config, stream_mode="values"):
        if "messages" not in event:
            continue
        messages = event["messages"]
        if len(messages) <= seen_count:
            continue
        new_msgs = messages[seen_count:]
        seen_count = len(messages)

        for msg in new_msgs:
            sse = _message_to_sse(msg)
            if sse:
                yield sse


@router.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    rate_limiter = get_rate_limiter()
    if rate_limiter is None:
        raise HTTPException(503, "Service not ready")

    allowed = await rate_limiter.check(req.user_id)
    if not allowed:
        raise HTTPException(429, "Too many requests")

    circuit_breaker = get_circuit_breaker()
    if circuit_breaker and await circuit_breaker.is_global_open():
        return sse_response(iter([sse_error("LLM unavailable")]))

    session_id = req.session_id or f"sess_{uuid.uuid4().hex[:12]}"

    import asyncio as _asyncio
    from lib.module_logger import log_activity as _log_act
    _asyncio.ensure_future(_log_act(req.user_id, "chat", "send_message", req.message[:100]))

    async def event_stream():
        try:
            async for sse_data in _run_agent(req, session_id):
                yield sse_data
        except Exception as e:
            logger.exception("stream_error", error=str(e))
            yield sse_error(str(e))
        finally:
            yield sse_event("done", {"session_id": session_id})

    return sse_response(event_stream())
