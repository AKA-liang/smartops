"""Generation history persistence for script/copywriter/compare modules."""
import json
import structlog
from decimal import Decimal

logger = structlog.get_logger()


async def save_generation(
    user_id: str,
    module: str,
    product_id: int | str | None,
    product_name: str,
    params: dict,
    content: str,
    price: float | None = None,
    duration_ms: int | None = None,
    status: str = "done",
    platform_product_id: str | None = None,
):
    if not user_id or user_id == "anonymous":
        return
    try:
        uid = int(user_id)
    except (ValueError, TypeError):
        return

    try:
        from lib.agent_pool import get_agent_pool
        pool = await get_agent_pool()

        price_decimal = Decimal(str(price)) if price is not None else None
        params_json = json.dumps(params, ensure_ascii=False)
        legacy_product_id = None
        if product_id is not None and str(product_id).isdigit():
            parsed = int(product_id)
            legacy_product_id = parsed if parsed <= 2147483647 else None

        try:
            await pool.execute(
                "INSERT INTO GenerationHistory "
                "(userId, module, productId, platformProductId, productName, params, content, priceAtTime, durationMs, status) "
                "VALUES (%s, %s, %s, %s, %s, CAST(%s AS JSON), %s, %s, %s, %s)",
                (
                    uid, module, legacy_product_id, platform_product_id, product_name[:200] if product_name else None,
                    params_json, content,
                    price_decimal, duration_ms, status,
                ),
            )
        except Exception as e:
            if "platformProductId" not in str(e):
                raise
            await pool.execute(
                "INSERT INTO GenerationHistory "
                "(userId, module, productId, productName, params, content, priceAtTime, durationMs, status) "
                "VALUES (%s, %s, %s, %s, CAST(%s AS JSON), %s, %s, %s, %s)",
                (
                    uid, module, legacy_product_id, product_name[:200] if product_name else None,
                    params_json, content,
                    price_decimal, duration_ms, status,
                ),
            )
        logger.info("generation_history_saved", module=module, product_id=product_id, content_len=len(content))
    except Exception as e:
        logger.warning("generation_history_save_failed", error=str(e)[:100])
