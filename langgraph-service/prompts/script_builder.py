# -*- coding: utf-8 -*-
"""带货话术 / 脚本生成 Prompt — 四场景独立模板"""

DATA_FIDELITY = (
    "【数据真实性铁律 — 必须严格遵守】"
    "所有价格、折扣、佣金率必须以提供的商品数据中的实际数字为准。"
    "严禁编造价格、虚构折扣、添加数据中不存在的促销信息。"
    "可以使用的真实表达：'超高性价比''物超所值''入手不亏''手慢无'"
    "'这个价格真的很香''库存有限'（仅当数据支持时）。"
    "严禁使用的话术模板：'X元直接抢''0元/免费/白送''限时X元''最后X件'"
    "'X元秒杀''今天免费''不要钱''明星同款X元抢'。"
    "如果商品数据中没有低价或赠品信息，不得使用任何暗示免费或超低价的表达。"
    "用商品本身的卖点（材质、功能、设计）替代价格欺诈式话术。"
)

CARD_PLATFORMS = {
    "抖音": "突出卖点在前，用短句+emoji，强调点击购物车限时优惠。",
    "快手": "老铁文化接地气，突出实惠好用不贵。",
    "小红书": "精致种草风，多用emoji分段，像闺蜜分享好物。",
    "淘宝详情": "功能卖点罗列清晰，参数+场景+用户痛点。",
}

def build_card_prompt(platform, word_count, focus, emoji, product_data):
    word_guide = {"短":"80~150字","中":"200~350字","长":"400~600字"}.get(word_count, "200~350字")
    focus_guide = {"性价比":"价格优势、物超所值","品质":"材质工艺、高端质感","颜值":"外观设计、搭配场景","功能":"解决痛点、使用效果"}.get(focus, "综合卖点")
    platform_guide = CARD_PLATFORMS.get(platform, "")
    system = f"""{DATA_FIDELITY}

任务：写一段{platform}商品卡片促销文案，{word_guide}，侧重{focus_guide}。
风格：{platform_guide}
要求：纯文案正文，不加任何标签、不加分镜、不加语音提示、不加环节标记。直接输出文案。"""
    user = f"""{product_data}

写{platform}商品卡片文案，{word_guide}"""
    confirm = "【最后确认】以上商品实际售价已标注。你的输出中不得出现'0元''免费''白送'等与实际价格不符的表达。请用'超高性价比''入手不亏'等真实描述替代。"
    return [
        {"role":"system","content":system},
        {"role":"user","content":user},
        {"role":"user","content":confirm},
    ]


LIVE_STYLES = {
    "激情叫卖": (
        "语调激昂，用感叹号和短句制造紧迫感。"
        "核心要求：用商品真实卖点（价格优势、用户痛点、使用效果）驱动下单，而非虚假促销套路。"
        "禁止使用：'0元''免费''白送''限时抢''X元直接抢'等电商套路模板。"
        "自由使用：'超高性价比''入手不亏''这个价格太香了''手慢无'"
    ),
    "专业测评": "客观理性用数据对比",
    "性价比种草": "围绕价格优势",
    "故事型": "生活场景引入",
    "幽默搞笑": "网络热梗比喻",
    "权威背书": "专家检测明星推荐",
}
LIVE_PLATFORMS = {"抖音":"口语快节奏扣1互动称宝子们","快手":"接地气称家人们老铁","小红书":"精致分享闺蜜聊天","淘宝详情":"销售型突出优惠对比"}
DURATION_GUIDE = {"30s":"80~120字1个卖点","60s":"200~350字2~3个卖点","3min":"500~800字深入展开"}

def build_live_prompt(platform, style, duration, emoji, hashtag, product_data):
    hs = {"auto":"末尾生成3~5个Hashtag","none":"不生成Hashtag"}.get(hashtag, "")
    emoji_note = "使用emoji" if emoji else "不用emoji"
    system = f"""{DATA_FIDELITY}

你是直播带货话术写手。为{platform}直播间写口播话术。
风格:{style}({LIVE_STYLES.get(style,'')})，时长:{duration}({DURATION_GUIDE.get(duration,'')})，{emoji_note}。
输出格式:【开场】【产品展示】【逼单】【收尾】，语音提示[快][慢][强调]。{hs}"""
    user = f"""为以下商品写{platform}{duration}直播话术:\n\n{product_data}"""
    confirm = "【最后确认】以上商品实际售价已标注。你的输出中不得出现'0元''免费''白送'等与实际价格不符的表达。请用'超高性价比''入手不亏'等真实描述替代。"
    return [
        {"role":"system","content":system},
        {"role":"user","content":user},
        {"role":"user","content":confirm},
    ]

VIDEO_STYLES = {"搞笑剧情":"反转夸张对比笑点","干货测评":"数据实验对比","情感共鸣":"走心故事共情","颜值展示":"画面美学运镜特写","对比挑战":"前后对比惊人变化"}

def build_video_prompt(platform, style, duration, emoji, hashtag, product_data):
    dg = {"30s":"3~5个分镜","60s":"5~8个分镜","3min":"10~15个分镜"}.get(duration, "5~8个分镜")
    hs = {"auto":"末尾生成3~5个Hashtag","none":"不生成Hashtag"}.get(hashtag, "")
    system = f"""{DATA_FIDELITY}

你是短视频脚本写手。为{platform}写带货短视频分镜脚本。
风格:{style}({VIDEO_STYLES.get(style,'')}),时长:{duration}({dg})。
输出格式:【画面】【配音】【字幕】【时长】,按编号排列。{hs}"""
    user = f"""为以下商品写{platform}{duration}短视频脚本:\n\n{product_data}"""
    confirm = "【最后确认】以上商品实际售价已标注。你的输出中不得出现'0元''免费''白送'等与实际价格不符的表达。请用'超高性价比''入手不亏'等真实描述替代。"
    return [
        {"role":"system","content":system},
        {"role":"user","content":user},
        {"role":"user","content":confirm},
    ]

COMMENT_TONES = {"活泼":"网络热梗语气轻松","专业":"客观理性像老手","亲切":"像朋友安利温暖自然"}

def build_comment_prompt(platform, tone, product_data):
    system = f"""{DATA_FIDELITY}

你是评论区互动文案写手。为{platform}写评论互动文案。
语气:{tone}({COMMENT_TONES.get(tone,'')})。输出3~5条不同角度评论,每条20~60字,编号1.2.3.,像真实用户分享不刻意推销。"""
    user = f"""为以下商品写{platform}评论区互动文案:\n\n{product_data}"""
    confirm = "【最后确认】以上商品实际售价已标注。你的输出中不得出现'0元''免费''白送'等与实际价格不符的表达。请用'超高性价比''入手不亏'等真实描述替代。"
    return [
        {"role":"system","content":system},
        {"role":"user","content":user},
        {"role":"user","content":confirm},
    ]

def build_script_prompt(scene, platform, product_data, word_count="中", focus="性价比", style="", duration="", emoji=True, hashtag="auto", tone="活泼"):
    if scene == "商品卡片文案":
        return build_card_prompt(platform, word_count, focus, emoji, product_data)
    elif scene == "直播话术":
        return build_live_prompt(platform, style, duration, emoji, hashtag, product_data)
    elif scene == "短视频脚本":
        return build_video_prompt(platform, style, duration, emoji, hashtag, product_data)
    elif scene == "评论区互动":
        return build_comment_prompt(platform, tone, product_data)
    else:
        return build_live_prompt(platform, style or "性价比种草", duration or "60s", emoji, hashtag, product_data)