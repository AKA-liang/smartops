"""Official Chanmama category definitions used by the sync service."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any


PRODUCT_TOP_CATEGORIES: list[dict[str, Any]] = [
    {"id": "22", "name": "服饰内衣", "keywords": ["服饰内衣", "女装", "男装", "童装", "内衣", "服饰配件"]},
    {"id": "18", "name": "鞋靴箱包", "keywords": ["鞋靴箱包", "女鞋", "男鞋", "箱包", "童鞋"]},
    {"id": "17", "name": "食品饮料", "keywords": ["食品饮料", "零食", "饮料", "酒类", "茶", "方便速食"]},
    {"id": "8", "name": "美妆护肤", "keywords": ["美妆护肤", "护肤品", "彩妆", "香水", "美妆工具"]},
    {"id": "13", "name": "运动户外", "keywords": ["运动户外", "运动鞋", "运动服", "户外", "健身"]},
    {"id": "19", "name": "日用百货", "keywords": ["日用百货", "个人护理", "生活日用", "家庭清洁", "收纳整理"]},
    {"id": "10", "name": "家居家纺", "keywords": ["家居家纺", "床上用品", "居家布艺", "家居饰品"]},
    {"id": "1", "name": "母婴用品", "keywords": ["母婴用品", "婴童用品", "奶粉", "尿裤", "孕产妇"]},
    {"id": "25", "name": "医药保健", "keywords": ["医药保健", "保健品", "滋补品", "医疗器械", "药品"]},
    {"id": "9", "name": "3C数码", "keywords": ["3C数码", "手机", "数码配件", "电脑", "智能设备"]},
    {"id": "20", "name": "厨卫家电", "keywords": ["厨卫家电", "大家电", "生活电器", "厨房电器", "厨具"]},
    {"id": "7", "name": "家具建材", "keywords": ["家具建材", "住宅家具", "厨房卫浴", "家装材料", "五金工具"]},
    {"id": "24", "name": "珠宝饰品", "keywords": ["珠宝饰品", "翡翠玉石", "黄金钻石", "时尚饰品", "珍珠"]},
    {"id": "15", "name": "玩具乐器", "keywords": ["玩具乐器", "动漫", "玩具", "童车", "乐器"]},
    {"id": "14", "name": "图书教育", "keywords": ["图书教育", "书籍", "文具", "学习用品", "教育音像"]},
    {"id": "11", "name": "礼品文创", "keywords": ["礼品文创", "古董文玩", "创意礼品", "婚庆节庆", "手工艺"]},
    {"id": "3", "name": "生鲜蔬果", "keywords": ["生鲜蔬果", "肉蛋", "水果", "海鲜水产", "蔬菜"]},
    {"id": "23", "name": "鲜花绿植", "keywords": ["鲜花绿植", "绿植园艺", "鲜花速递"]},
    {"id": "21", "name": "宠物用品", "keywords": ["宠物用品", "宠物食品", "宠物服饰", "宠物保健"]},
    {"id": "5", "name": "汽配摩托", "keywords": ["汽配摩托", "汽车配件", "汽车装饰", "维修保养", "电动车"]},
    {"id": "4", "name": "钟表配饰", "keywords": ["钟表配饰", "钟表", "眼镜"]},
    {"id": "2", "name": "本地生活", "keywords": ["本地生活", "教育培训", "电影演出", "医疗服务", "汽车服务"]},
    {"id": "6", "name": "二手商品", "keywords": ["二手商品", "二手3C数码", "二手奢侈品", "二手鞋服", "二手百货"]},
    {"id": "12", "name": "奢侈品", "keywords": ["奢侈品"]},
    {"id": "26", "name": "原料包装", "keywords": ["原料包装", "包装", "橡塑材料", "工业耗材", "物流设备"]},
    {"id": "16", "name": "其他", "keywords": ["其他", "农资农具", "机械设备", "畜牧养殖"]},
]


STAR_TOP_CATEGORIES: list[str] = [
    "颜值",
    "时尚",
    "亲子",
    "美食",
    "居家",
    "随拍",
    "音乐",
    "舞蹈",
    "人文社科",
    "旅游",
    "萌宠",
    "个人管理",
    "校园教育",
    "科技",
    "汽车",
    "医疗健康",
    "剧情演绎",
    "影视",
    "综艺",
    "时政社会",
    "游戏",
    "体育",
    "健身",
    "休闲",
    "科普",
    "财经",
    "二次元",
    "三农",
    "明星八卦",
]


def product_category_keywords(max_keywords: int = 3) -> OrderedDict[str, list[str]]:
    max_keywords = max(1, max_keywords)
    groups: OrderedDict[str, list[str]] = OrderedDict()
    for category in PRODUCT_TOP_CATEGORIES:
        keywords = []
        for keyword in category["keywords"]:
            if keyword not in keywords:
                keywords.append(keyword)
            if len(keywords) >= max_keywords:
                break
        groups[category["name"]] = keywords
    return groups


def product_category_names() -> list[str]:
    return [category["name"] for category in PRODUCT_TOP_CATEGORIES]


def product_category_id_map() -> dict[str, str]:
    return {category["id"]: category["name"] for category in PRODUCT_TOP_CATEGORIES}


def star_category_keywords() -> list[str]:
    return list(STAR_TOP_CATEGORIES)


def extract_product_top_categories(data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"id": str(item.get("id", "")), "name": str(item.get("label", "")), "children": item.get("sub") or []}
        for item in data
        if item.get("id") is not None and item.get("label")
    ]


def extract_star_top_categories(data: list[dict[str, Any]]) -> list[str]:
    return [
        str(item.get("cat_name") or item.get("id") or "")
        for item in data
        if item.get("cat_name") or item.get("id")
    ]
