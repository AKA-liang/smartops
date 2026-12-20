# prompts/copywriter.py

PLATFORM_RULES = {
    "抖音": (
        "短文案风格，前三句必须抓住用户注意力，使用口语化表达和强烈情绪词。"
        "可用感叹号和问句增强互动感。禁止官方腔和营销套话。"
        "价格信息需来自商品数据，禁止编造'0元''免费''白送'等不实价格。"
    ),
    "小红书": (
        "第一人称种草口吻，像朋友分享好物一样自然。多用短句和 emoji，每条文案 1~3 段。"
        "禁止使用营销话术。强调个人真实体验视角。尾部自动追加标签。"
    ),
    "微信朋友圈": (
        "生活化分享风格，不超过 6 行，可用 emoji 点缀但不过量。"
        "语气轻松自然，像日常发朋友圈一样。不写正式产品介绍。"
    ),
    "淘宝详情页": (
        "电商详情页风格，功能卖点罗列清晰，用数据支撑论点（销量、好评率等）。"
        "语言规范专业，禁止使用夸张宣传语。段落分明，便于用户快速扫描。"
    ),
    "快手": (
        "接地气的老铁风格，口语化极强，可用方言表达。直接爽快，利益点前置。"
        "强调性价比和实用性。"
        "价格信息需来自商品数据，禁止编造'0元''免费''白送'等不实价格。"
    ),
}

STYLE_RULES = {
    "专业正式": "使用规范用语，逻辑严密，数据论证充分，功能参数罗列清晰。",
    "活泼俏皮": (
        "大量使用口语、疑问句，语气年轻有活力，强调互动感和趣味性。"
        "禁止使用'0元''免费''白送''限时抢'等电商套路话术。"
        "自由使用'超高性价比''入手不亏''这个价格很香'等真实描述。"
    ),
    "激情促销": (
        "利益点前置，用商品真实卖点驱动购买欲望。"
        "禁止使用：'0元''免费''白送''限时抢''X元直接抢'等价格欺诈话术。"
        "自由使用：'超高性价比''入手不亏''这个价格很香''库存有限'（仅当数据支持时）"
    ),
    "简洁种草": "极简短句，第一人称视角，用 emoji 替代标点，强调个人真实体验。",
    "小红书风": "1~3 图配文风格，标签丰富，话题感强，像真实的购物分享笔记。",
}

FOCUS_DESC = {
    "性价比": "重点突出价格优势和实用价值",
    "品质高端": "重点突出材质、工艺、品牌调性，强调品质感和档次",
    "功能强大": "重点突出产品核心功能和技术优势，强调解决了什么问题",
    "颜值设计": "重点突出外观设计、颜色、时尚感，强调视觉吸引力和审美",
    "送礼推荐": "重点突出礼盒包装、适用场景（生日/节日/纪念日），强调心意和仪式感",
}

WORD_COUNT_MAP = {
    "短": "50~100 字",
    "中": "100~200 字",
    "长": "200~400 字",
}

MAX_TOKENS_MAP = {
    "短": 200,
    "中": 400,
    "长": 800,
}


def _build_product_text(product_data):
    import json as _json
    try:
        data = _json.loads(product_data) if isinstance(product_data, str) else product_data
    except (_json.JSONDecodeError, TypeError):
        return str(product_data) + (
            "\n\n【铁律】以上售价为商品真实价格。"
            "生成内容中所有价格数字必须与上述售价严格一致，"
            "不得编造任何折扣、'0元'、'免费'等虚假促销信息。"
        )
    if not isinstance(data, dict):
        return str(product_data)
    lines = []
    basic = data.get("basic", {})
    if basic:
        lines.append("商品名称：" + str(basic.get("product_name", "")))
        if basic.get("sub_product_name"):
            lines.append("规格：" + str(basic["sub_product_name"]))
        lines.append("类目：" + str(basic.get("category_name", "")))
        lines.append("店铺：" + str(basic.get("shop_name", "")))
        if basic.get("platform"):
            lines.append("平台：" + str(basic["platform"]))
    price = data.get("price", {})
    if price:
        p = price.get("price")
        if p is not None and p > 0:
            parts = ["售价：¥" + str(p)]
        elif p is not None:
            parts = ["售价：价格待确认"]
        else:
            parts = []
        hp = price.get("highest_price")
        if hp is not None and hp != p:
            parts.append("最高价：¥" + str(hp))
        lp = price.get("lowest_price")
        if lp is not None and lp != p:
            parts.append("最低价：¥" + str(lp))
        if parts:
            lines.append(" | ".join(parts))
    sales = data.get("sales", {})
    if sales:
        parts = []
        for k, label in [("sales_30d", "近30天销量"), ("comment_score", "好评率"), ("comment_num", "评价数")]:
            v = sales.get(k)
            if v is not None:
                parts.append(label + "：" + str(v))
        if parts:
            lines.append(" | ".join(parts))
    commission = data.get("commission", {})
    if commission:
        parts = []
        for k, label in [("captain_rate", "团长佣金率"), ("common_rate", "普通佣金率")]:
            v = commission.get(k)
            if v is not None:
                parts.append(label + "：" + str(v) + "%")
        if parts:
            lines.append(" | ".join(parts))
    supplier = data.get("supplier", {})
    if supplier:
        parts = []
        for k, label in [("shop_name", "店铺"), ("brand_name", "品牌"), ("dsr", "商家评分")]:
            v = supplier.get(k)
            if v is not None:
                parts.append(label + "：" + str(v))
        if parts:
            lines.append(" | ".join(parts))
    logistics = data.get("logistics", {})
    if logistics and logistics.get("text"):
        lines.append("物流：" + str(logistics["text"]))
    promotion = data.get("promotion", {})
    if promotion:
        parts = []
        if promotion.get("activity_name"):
            parts.append("活动：" + str(promotion["activity_name"]))
        if promotion.get("free_sample"):
            parts.append("支持免费领样")
        if parts:
            lines.append(" | ".join(parts))
    images = data.get("images", [])
    if images:
        lines.append("商品图片（共 " + str(len(images)) + " 张）：")
        for i, url in enumerate(images[:5], 1):
            lines.append("  图" + str(i) + "：" + url)
    return "\n".join(lines)


def _extract_price(product_data) -> float | None:
    import json as _json
    try:
        data = _json.loads(product_data) if isinstance(product_data, str) else product_data
        p = (data.get("price", {}) or {}).get("price")
        return round(float(p), 2) if p is not None and p > 0 else None
    except Exception:
        return None


def hashtag_instruction(mode):
    if mode == "auto":
        return "自动生成 — 文末自动生成 3~5 个话题标签（#关键词1 #关键词2）"
    elif mode == "manual":
        return "手动指定 — 文末使用用户指定的标签"
    return "不生成 — 不在文末添加标签"


def build_copywriter_prompt(platform, style, word_count, focus, emoji, hashtag, product_data):
    text = _build_product_text(product_data)
    price_val = _extract_price(product_data)
    pr = PLATFORM_RULES.get(platform, "")
    sr = STYLE_RULES.get(style, "")
    fr = FOCUS_DESC.get(focus, "")
    wr = WORD_COUNT_MAP.get(word_count, "100~200 字")
    em = "开启 — 适度使用 emoji" if emoji else "关闭 — 不使用 emoji"
    system = (
        "你是一个专业的电商文案写手。\n\n"
        "【合规约束 — 必须严格遵守】\n"
        "- 所有价格、折扣必须以提供的商品数据中的实际数字为准\n"
        "- 严禁使用的话术模板：'X元直接抢''0元/免费/白送''限时X元''最后X件'\n"
        "  'X元秒杀''今天免费''不要钱'等价格欺诈式表达\n"
        "- 可以使用的真实表达：'超高性价比''物超所值''入手不亏'\n"
        "  '这个价格真的很香''库存有限'（仅当数据支持时）\n"
        "- 如果商品数据中没有低价或赠品信息，不得使用任何暗示免费或超低价的表达\n"
        "- 用商品本身的卖点（材质、功能、设计）替代价格欺诈式话术\n\n"
        "【目标平台】" + platform + "\n" + pr + "\n\n"
        "【文案风格】" + style + "\n" + sr + "\n\n"
        "【卖点侧重】" + focus + "\n" + fr + "\n\n"
        "【字数要求】" + wr + "\n\n"
        "【表情符号】" + em + "\n"
        "【Hashtag】" + hashtag_instruction(hashtag) + "\n\n"
        "【格式要求】\n"
        "- 只输出文案内容，不要加引导语\n"
        "- 不要输出思考过程\n"
        "- 第一句就要吸引读者"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "请为以下商品撰写" + platform + "平台的营销文案：\n\n" + text},
        {"role": "user", "content": (
            f"【最后确认】这个商品的实际售价为 ¥{price_val}，请在文案中使用这个真实价格。"
            f"禁止出现'0元''免费''白送''X元直接抢'等不实表达。"
            f"请用'超高性价比''入手不亏''这个价格真的很香'等真实描述替代。"
        ) if price_val else (
            "【最后确认】你的输出中不得出现'0元''免费''白送'等与实际价格不符的表达。"
            "请用'超高性价比''入手不亏'等真实描述替代。"
        )},
    ]


def get_max_tokens(word_count):
    return MAX_TOKENS_MAP.get(word_count, 400)
