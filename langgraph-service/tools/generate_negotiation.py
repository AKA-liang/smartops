import json
import structlog
from lib.llm_client import LLMClient
from lib.product_identity import ProductIdentityError, resolve_product_identities
from lib.product_read_repo import ProductReadUnavailable, get_product_read_repo
from tools.registry import register

logger = structlog.get_logger()
_llm = LLMClient()

SCHEMA = {
    "type": "object",
    "properties": {
        "product_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "参考的商品ID列表",
        },
        "target_scenario": {
            "type": "string",
            "enum": ["首次合作", "续约压价", "增量采购", "换供应商"],
            "description": "谈判场景",
        },
    },
    "required": ["product_ids"],
}

NEGOTIATION_PROMPT = """你是资深采购谈判专家。基于以下平台商品数据，为用户生成谈判话术和建议。

商品数据：
{product_data}

谈判场景：{scenario}

要求：
1. 建议目标价格区间（模糊化，使用"XX元左右"、"XX-XX区间"等表述，不公开具体成本价）
2. 提供3-5条谈判要点（从价格、佣金、销量、供应商等多角度）
3. 根据谈判场景调整策略（首次合作侧重建立关系，续约压价侧重历史数据，增量采购侧重规模优势，换供应商侧重横向对比）
4. 语言专业但通俗
5. 结尾附加提示：⚠ 含商业敏感数据，请确认分享对象后再传播

请你直接生成谈判参考内容："""


async def _handler(params: dict) -> dict:
    product_ids = params.get("product_ids", [])
    scenario = params.get("target_scenario", "首次合作")
    viewer_role = params.get("_viewer_role", "purchaser")

    if not product_ids:
        return {"success": False, "data": None, "error": "product_ids 不能为空"}

    repo = get_product_read_repo()
    try:
        identities = await resolve_product_identities(product_ids, require_online=False)
    except ProductIdentityError as e:
        return {"success": False, "data": None, "error": str(e)}
    if not identities:
        return {"success": False, "data": None, "error": "未找到指定商品"}
    source_ids = [identity.source_row_id for identity in identities]
    placeholders = ",".join(["%s"] * len(source_ids))
    sql = (
        "SELECT id AS source_row_id, product_id, product_name, category_name AS category, "
        "CASE WHEN product_online=1 THEN '上架' ELSE '下架' END AS status, "
        "product_price/100 AS platform_price, "
        "ABS(CAST(IFNULL(NULLIF(commission_rate,''),'0') AS DECIMAL(10,2)))/10000 AS commission_rate, "
        "sales AS sales_volume_30d, "
        "NULL AS positive_rate, "
        "shop_name AS supplier_name, "
        "'' AS supplier_region, "
        "NULL AS cost_price "
        f"FROM regimental_activity_seller WHERE deleted=0 AND id IN ({placeholders})"
    )
    try:
        result = await repo.query(sql, tuple(source_ids))
    except ProductReadUnavailable as e:
        return {"success": False, "data": None, "error": str(e)[:200]}
    products = result.rows

    if not products:
        return {"success": False, "data": None, "error": "未找到指定商品"}

    product_text = ""
    for p in products:
        comm = round(float(p.get("commission_rate", 0)) * 100, 1)
        product_text += (
            f"- {p['product_name']}（{p['category']}），"
            f"平台价{p.get('platform_price', '?')}元，"
            f"佣金{comm}%，"
            f"30天销量{p.get('sales_volume_30d', 0)}，"
        )
        if viewer_role == "admin" and p.get("cost_price"):
            product_text += f"成本{p['cost_price']}元，"
        product_text += f"供应商:{p.get('supplier_region', '未知')}\n"

    prompt = NEGOTIATION_PROMPT.format(product_data=product_text, scenario=scenario)
    messages = [{"role": "user", "content": prompt}]

    full_text = ""
    async for chunk in _llm.chat_stream(messages, scenario="negotiation"):
        if chunk["type"] == "token":
            full_text += chunk.get("content", "")
        elif chunk["type"] == "error":
            return {"success": False, "data": None, "error": chunk.get("message", "")}

    safety_note = "\n\n---\n⚠ 含商业敏感数据，请确认分享对象后再传播"
    return {
        "success": True,
        "data": {
            "script": full_text + safety_note,
            "scenario": scenario,
            "product_count": len(products),
            **result.metadata(),
        },
    }


register(
    name="generate_negotiation_script",
    description="基于内部商品数据和市场行情，生成谈判话术和建议目标价格。会脱敏模糊化成本数据。",
    parameters=SCHEMA,
    handler=_handler,
)
