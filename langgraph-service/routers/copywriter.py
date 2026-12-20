import asyncio
import time
import structlog

from fastapi import APIRouter, Request
from pydantic import BaseModel
from lib.llm_client import LLMClient
from lib.sse_utils import sse_token, sse_error, sse_done, sse_response
from prompts.copywriter import build_copywriter_prompt, get_max_tokens, _extract_price

logger = structlog.get_logger()

router = APIRouter()


class CopywriterRequest(BaseModel):
    product_data: str
    platform: str = "小红书"
    style: str = "简洁种草"
    word_count: str = "中"
    focus: str = "性价比"
    emoji: bool = True
    hashtag: str = "auto"


@router.post("/copywriter")
async def copywriter_stream(req: CopywriterRequest, request: Request):
    """Generate e-commerce copywriting via LLM, SSE streaming."""
    user_id = request.headers.get("x-user-id", "anonymous")
    _history_product_id = None
    _history_platform_product_id = None
    _history_product_name = ""
    _history_price = _extract_price(req.product_data)

    # Try to extract product info from product_data JSON
    try:
        import json as _json
        pd = _json.loads(req.product_data) if isinstance(req.product_data, str) else req.product_data
        if isinstance(pd, dict):
            basic = pd.get("basic", {})
            _history_product_name = basic.get("product_name", "") or ""
            _history_platform_product_id = str(pd.get("product_id") or basic.get("platform_product_id") or basic.get("product_id") or "") or None
            _history_product_id = pd.get("source_row_id") or (pd.get("identity") or {}).get("source_row_id")
    except (_json.JSONDecodeError, TypeError):
        pass

    messages = build_copywriter_prompt(
        platform=req.platform,
        style=req.style,
        word_count=req.word_count,
        focus=req.focus,
        emoji=req.emoji,
        hashtag=req.hashtag,
        product_data=req.product_data,
    )

    _history_params = {
        "platform": req.platform, "style": req.style, "word_count": req.word_count,
        "focus": req.focus, "emoji": req.emoji, "hashtag": req.hashtag,
    }
    max_tokens = get_max_tokens(req.word_count)

    async def event_stream():
        llm = LLMClient()
        accumulated = ""
        discarded = False
        t0 = time.time()

        async def _save():
            from lib.generation_history import save_generation
            await save_generation(
                user_id=user_id,
                module="copywriter",
                product_id=_history_product_id,
                platform_product_id=_history_platform_product_id,
                product_name=_history_product_name,
                params=_history_params,
                content=accumulated,
                price=_history_price,
                duration_ms=int((time.time() - t0) * 1000),
            )

        async def _log():
            import json as _json
            from lib.module_logger import log_module_call
            await log_module_call(
                user_id=user_id,
                module="copywriter",
                action="generate",
                input_preview=_json.dumps(_history_params, ensure_ascii=False)[:500],
                output_preview=accumulated.strip()[:500],
                latency_ms=int((time.time() - t0) * 1000),
                success=True,
            )

        async def _log_error(reason=""):
            import json as _json
            from lib.module_logger import log_module_call
            preview = (accumulated or reason or "")[:500]
            await log_module_call(
                user_id=user_id,
                module="copywriter",
                action="generate",
                input_preview=_json.dumps(_history_params, ensure_ascii=False)[:500],
                output_preview=preview,
                latency_ms=int((time.time() - t0) * 1000),
                success=False,
                error_msg="cancelled" if reason == "cancelled" else reason[:200],
            )

        try:
            async for chunk in llm.chat_stream(messages=messages, tools=None, scenario="copywriter", max_tokens=max_tokens):
                if chunk["type"] == "token":
                    accumulated += chunk["content"]
                    yield sse_token(chunk["content"])
                elif chunk["type"] == "error":
                    discarded = True
                    yield sse_error(chunk.get("message", "LLM error"))
                    return
            yield sse_done()

            if not discarded and accumulated.strip():
                asyncio.create_task(_save())
                asyncio.create_task(_log())
        except asyncio.CancelledError:
            # Client disconnected; do not re-raise since the SSE connection is already dead
            discarded = True
            asyncio.create_task(_log_error("cancelled"))
            logger.info("copywriter_cancelled")
        except Exception as e:
            discarded = True
            asyncio.create_task(_log_error(str(e)))
            logger.error("copywriter_error", error=str(e))
            yield sse_error(str(e))

    return sse_response(event_stream())
