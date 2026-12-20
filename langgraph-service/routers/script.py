import asyncio
import time
import structlog

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from lib.llm_client import LLMClient
from lib.product_identity import resolve_product_identity
from lib.product_read_repo import get_product_read_repo
from lib.sse_utils import sse_token, sse_error, sse_done, sse_response
from prompts.script_builder import build_script_prompt

logger = structlog.get_logger()

router = APIRouter()


class ScriptRequest(BaseModel):
    product_data: str = ""
    product_id: str = ""
    scene: str = "直播话术"
    platform: str = "抖音"
    word_count: str = "中"
    focus: str = "性价比"
    style: str = "激情叫卖"
    duration: str = "60s"
    emoji: bool = True
    hashtag: str = "auto"
    tone: str = "活泼"


@router.post("/script")
async def script_stream(req: ScriptRequest, request: Request):
    """Generate带货话术/脚本 via LLM, SSE streaming."""
    user_id = request.headers.get("x-user-id", "anonymous")
    product_data = req.product_data
    _history_product_id = None
    _history_platform_product_id = req.product_id.strip() if req.product_id else None
    _history_product_name = ""
    _history_price = None

    if req.product_id and not product_data:
        try:
            import json as _json
            identity = await resolve_product_identity(req.product_id, require_online=False)
            _history_product_id = identity.source_row_id
            _history_platform_product_id = identity.product_id
            repo = get_product_read_repo()
            result = await repo.query_one(
                "SELECT id, product_name, category_name, shop_name, "
                "product_price, lowest_price, highest_price, commission_rate, common_commission_rate, "
                "sales, dsr, logistics_info, activity_name "
                "FROM regimental_activity_seller WHERE id = %s AND deleted = 0",
                (identity.source_row_id,),
            )
            seller = result.first
            if seller:
                _history_product_name = seller.get("product_name", "") or ""
                lines = []
                lines.append(f"商品名称：{_history_product_name}")
                lines.append(f"类目：{seller.get('category_name', '')}")
                lines.append(f"店铺：{seller.get('shop_name', '')}")

                _price = seller.get('product_price') or seller.get('lowest_price')
                if _price:
                    lines.append(f"售价：{round(float(_price)/100, 2)}元")
                    _history_price = round(float(_price) / 100, 2)
                else:
                    lines.append("售价：价格待确认")

                _comm = seller.get('commission_rate')
                if _comm:
                    lines.append(f"团长佣金率：{round(float(_comm)/100, 2)}%")
                _comm2 = seller.get('common_commission_rate')
                if _comm2:
                    lines.append(f"普通佣金率：{round(float(_comm2)/100, 2)}%")
                lines.append(f"近30天销量：{seller.get('sales', 0)}件")
                lines.append(f"商家DSR评分：{seller.get('dsr', 'N/A')}分")
                lines.append(f"物流：{seller.get('logistics_info', '')}")
                if seller.get('activity_name'):
                    lines.append(f"活动：{seller.get('activity_name')}")
                product_data = "\n".join(lines)
        except Exception as e:
            logger.warning("script_product_fetch_failed", error=str(e)[:100])

    if not product_data:
        raise HTTPException(400, "请提供商品信息或商品ID")

    logger.info("script_scene", scene=req.scene)
    _history_params = {
        "scene": req.scene, "platform": req.platform, "word_count": req.word_count,
        "focus": req.focus, "style": req.style, "duration": req.duration,
        "emoji": req.emoji, "hashtag": req.hashtag, "tone": req.tone,
        "product_id": _history_platform_product_id,
        "source_row_id": _history_product_id,
    }
    messages = build_script_prompt(
        scene=req.scene,
        platform=req.platform,
        product_data=product_data,
        word_count=req.word_count,
        focus=req.focus,
        style=req.style,
        duration=req.duration,
        emoji=req.emoji,
        hashtag=req.hashtag,
        tone=req.tone,
    )

    async def event_stream():
        llm = LLMClient()
        accumulated = ""
        discarded = False
        t0 = time.time()

        async def _save():
            from lib.generation_history import save_generation
            await save_generation(
                user_id=user_id,
                module="script",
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
                module="script",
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
                module="script",
                action="generate",
                input_preview=_json.dumps(_history_params, ensure_ascii=False)[:500],
                output_preview=preview,
                latency_ms=int((time.time() - t0) * 1000),
                success=False,
                error_msg="cancelled" if reason == "cancelled" else reason[:200],
            )

        try:
            async for chunk in llm.chat_stream(messages=messages, tools=None, scenario="script"):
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
            logger.info("script_cancelled")
        except Exception as e:
            discarded = True
            asyncio.create_task(_log_error(str(e)))
            logger.error("script_error", error=str(e))
            yield sse_error(str(e))

    return sse_response(event_stream())
