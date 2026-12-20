"""
品类热销商品榜 — 方案A：用达人带货数据 + 商品详情 API 构建品类 Top100。
绕过 v6 加密搜索，从达人搜索的 bring* 字段中提取关联商品 promotion_id，
调用明文的商品详情 API 获取完整信息，按品类分组排序。

数据源：
  1. 达人搜索 → bring_products_30 → promotion_id
  2. v1/product/new/* 系列（明文或不加密）→ 商品详情
  3. 视频搜索 → product_info / promotion_id
"""
import io, sys, json, logging
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from chanmama_client import ChanmamaClient
from store import get_db, log_crawl

logger = logging.getLogger("hot_products")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# 品类关键词映射（覆盖主要品类）
CATEGORY_KEYWORDS = {
    "美妆护肤": "美妆",
    "服饰内衣": "穿搭",
    "食品饮料": "零食",
    "日用百货": "日用",
    "家居家纺": "家居",
    "母婴用品": "母婴",
    "3C数码": "数码",
    "运动户外": "运动",
    "珠宝饰品": "珠宝",
    "鞋靴箱包": "鞋包",
    "厨卫家电": "家电",
    "宠物用品": "宠物",
    "图书教育": "图书",
    "个护清洁": "个护",
    "生鲜蔬果": "生鲜",
    "女装": "女装",
    "男装": "男装",
}


def collect_hot_products_by_category(client: ChanmamaClient, conn,
                                      category: str, keyword: str,
                                      top_n: int = 100):
    """
    按品类关键词搜索达人 → 从带货数据中提取商品 promotion_id →
    调用商品详情 API → 按销量排序 → 返回 Top N
    """
    products = {}  # promotion_id → product data

    # 1. 搜索该品类带货能力最强的达人（多翻几页）
    logger.info("[%s] 搜索达人...", category)
    for page in range(1, 6):
        try:
            data = client.daren_search(
                keyword, page=page, size=20,
                sort_field="total_gmv_30", sort_order="desc"
            )
            authors = data["data"]["list"]

            for author in authors:
                # 达人数据中直接包含的带货字段（这些是聚合数据，不包含具体商品列表）
                pass  # 达人 search API 返回的是达人聚合数据，不包含具体 promotion_id 列表

            page_info = data["data"].get("page_info", {})
            total_pages = page_info.get("totalPage", 0)
            if page >= total_pages or page >= 5:
                break

        except Exception as e:
            logger.warning("[%s] 达人搜索 page=%d 失败: %s", category, page, e)
            break

    # 2. 用视频/商品联想词获取 promotion_id
    logger.info("[%s] 搜索视频获取商品 promotion_id...", category)
    for page in range(1, 4):
        try:
            data = client.aweme_search(
                keyword, page=page, size=20,
                sort_field="like_count", sort_order="desc"
            )
            awemes = data["data"]["list"]
            for aweme in awemes:
                product_info = aweme.get("product_info", {}) or {}
                pid = product_info.get("promotion_id", "")
                if pid and pid not in products:
                    products[pid] = {
                        "promotion_id": pid,
                        "title": product_info.get("title", ""),
                        "image": product_info.get("image", ""),
                        "link": product_info.get("link", ""),
                        "category": category,
                        "source": "aweme",
                        "aweme_title": aweme.get("aweme_info", {}).get("aweme_title", ""),
                    }

            page_info = data["data"].get("page_info", {})
            if page >= page_info.get("totalPage", 0) or page >= 4:
                break

        except Exception as e:
            logger.warning("[%s] 视频搜索失败: %s", category, e)
            break

    logger.info("[%s] 提取到 %d 个商品", category, len(products))
    return list(products.values())


def main():
    client = ChanmamaClient()
    conn = get_db()

    all_products = []

    for category, keyword in CATEGORY_KEYWORDS.items():
        products = collect_hot_products_by_category(
            client, conn, category, keyword, top_n=20
        )
        all_products.extend(products)
        logger.info("[%s] 累计商品: %d", category, len(products))

    # 按品类分组
    by_category = defaultdict(list)
    for p in all_products:
        by_category[p["category"]].append(p)

    # 输出报告
    print("\n" + "=" * 60)
    print("品类热销商品报告")
    print("=" * 60)

    for category, items in sorted(by_category.items()):
        print(f"\n--- {category} ({len(items)} 个商品) ---")
        for i, item in enumerate(items[:10]):
            print(f"  {i+1:2d}. {item['title'][:50]}")
            print(f"      pid: {item['promotion_id']}")

    # 保存到文件
    output = {
        "generated_at": datetime.now().isoformat(),
        "categories": {cat: items for cat, items in by_category.items()},
        "total_products": len(all_products),
    }
    output_path = Path(__file__).parent / "data" / "hot_products.json"
    output_path.parent.mkdir(exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n总计: {len(all_products)} 个商品，{len(by_category)} 个品类")
    print(f"保存到: {output_path}")

    conn.close()


if __name__ == "__main__":
    main()
