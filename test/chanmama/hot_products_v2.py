"""
每日品类热销榜 Top100 — 完整管道

策略：
  1. 使用多个关键词搜索视频，收集 promotion_id
  2. 调用 /v1/product/detail 获取每个商品的销售数据
  3. 按 day30_amount（月销售额）排名，取每品类 Top 100
  4. 每天增量存储到 SQLite，保留历史快照
"""
import io, sys, json, time, logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))

from chanmama_client import ChanmamaClient, APIError
from store import get_db, log_crawl

logger = logging.getLogger("hot_products_v2")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

DATA_DIR = Path(__file__).parent / "data"

# 品类 → 多维关键词（覆盖更多商品发现路径）
CATEGORY_KEYWORDS = {
    "美妆护肤": ["美妆", "护肤品", "面膜", "口红", "粉底", "精华"],
    "服饰内衣": ["穿搭", "衣服", "内衣", "连衣裙", "T恤", "衬衫"],
    "食品饮料": ["零食", "美食", "饮料", "坚果", "糕点", "辣条"],
    "日用百货": ["日用", "百货", "收纳", "纸巾", "雨伞", "杯子"],
    "家居家纺": ["家居", "家纺", "四件套", "枕头", "床垫", "被子"],
    "母婴用品": ["母婴", "宝宝", "奶粉", "尿不湿", "湿巾", "玩具"],
    "3C数码": ["数码", "手机", "耳机", "充电器", "钢化膜", "数据线"],
    "运动户外": ["运动", "户外", "跑步鞋", "瑜伽", "帐篷", "球拍"],
    "珠宝饰品": ["珠宝", "饰品", "项链", "耳环", "手镯", "戒指"],
    "鞋靴箱包": ["鞋", "包包", "靴子", "运动鞋", "凉鞋", "高跟鞋"],
    "厨卫家电": ["家电", "厨房", "电饭煲", "空气炸锅", "热水壶", "冰箱"],
    "宠物用品": ["宠物", "猫粮", "狗粮", "猫砂", "猫罐头", "狗狗零食"],
    "图书教育": ["图书", "教育", "绘本", "字帖", "试卷", "书籍"],
    "个护清洁": ["个护", "牙刷", "牙膏", "洗发水", "沐浴露", "洗衣液"],
    "生鲜蔬果": ["生鲜", "水果", "蔬菜", "姜蒜", "鸡蛋", "牛肉"],
    "女装": ["女装", "裙子", "牛仔裤女", "卫衣女", "针织衫", "旗袍"],
    "男装": ["男装", "Polo衫", "T恤男", "卫裤男", "夹克", "西装"],
}


def collect_promotion_ids(client: ChanmamaClient, keyword: str, max_pages: int = 3) -> list:
    """从一个关键词搜索视频，提取 promotion_ids"""
    pids = []
    for page in range(1, max_pages + 1):
        try:
            data = client.aweme_search(keyword, page=page, size=20,
                                       sort_field="like_count", sort_order="desc")
            awemes = data.get("data", {}).get("list", [])
            for aweme in awemes:
                product = aweme.get("product_info", {}) or {}
                pid = product.get("promotion_id", "")
                if pid and pid not in [p["promotion_id"] for p in pids]:
                    pids.append({
                        "promotion_id": pid,
                        "product_title": product.get("title", ""),
                        "image": product.get("image", ""),
                        "aweme_title": (aweme.get("aweme_info", {}) or {}).get("aweme_title", ""),
                        "author_id": (aweme.get("author_info", {}) or {}).get("author_id", ""),
                    })

            page_info = data.get("data", {}).get("page_info", {})
            if page >= page_info.get("totalPage", 0) or not awemes:
                break
        except APIError as e:
            if "频繁" in str(e) or "80002" in str(e):
                logger.warning("  [%s] 限流，等待 5s...", keyword)
                time.sleep(5)
                continue
            logger.warning("  [%s] API错误: %s", keyword, e)
            break
        except Exception as e:
            logger.warning("  [%s] 异常: %s", keyword, e)
            break
    return pids


def get_product_details(client: ChanmamaClient, pids: list) -> dict:
    """批量获取商品详情（带限速）"""
    details = {}
    for i, p in enumerate(pids):
        pid = p["promotion_id"]
        try:
            data = client.get("/v1/product/detail", params={"promotion_id": pid})
            inner = data.get("data", {})
            details[pid] = {**p, **inner}
        except APIError as e:
            if "频繁" in str(e):
                logger.warning("  限流，等待 10s...")
                time.sleep(10)
                try:
                    data = client.get("/v1/product/detail", params={"promotion_id": pid})
                    details[pid] = {**p, **data.get("data", {})}
                except Exception:
                    pass
            else:
                logger.debug("  [%s] detail error: %s", pid[:12], e)
        except Exception as e:
            logger.debug("  [%s] error: %s", pid[:12], e)

        if (i + 1) % 20 == 0:
            logger.info("  ... %d/%d", i + 1, len(pids))
        time.sleep(0.3)
    return details


def rank_products(details: dict, top_n: int = 100) -> list:
    """按 day30_amount 排名"""
    ranked = []
    for pid, d in details.items():
        day30_amt = d.get("day30_amount") or d.get("day30_amount_v2") or 0
        day30_vol = d.get("day30_volume") or d.get("day30_volume_v2") or 0
        sales = d.get("sales") or 0
        price = d.get("discount_price") or d.get("final_price") or 0

        ranked.append({
            "promotion_id": pid,
            "title": d.get("title") or d.get("product_title", ""),
            "image": d.get("image", ""),
            "day30_amount": float(day30_amt),
            "day30_volume": int(day30_vol),
            "day_amount": float(d.get("day_amount") or d.get("day_amount_v2") or 0),
            "day_volume": int(d.get("day_volume") or d.get("day_volume_v2") or 0),
            "sales": int(sales),
            "price": float(price),
            "market_price": int(d.get("market_price") or 0),
            "shop_name": d.get("shop_name", ""),
            "brand_name": d.get("brand_name", ""),
            "good_comment_rate": d.get("good_comment_rate", 0),
            "aweme_count_30": int(d.get("day30_aweme_count") or 0),
            "live_count_30": int(d.get("day30_live_count") or 0),
            "author_count_30": int(d.get("day30_author_count") or 0),
            "v11_category": d.get("v11_category", {}).get("name", ""),
        })
    ranked.sort(key=lambda x: x["day30_amount"], reverse=True)
    return ranked[:top_n]


def save_daily_snapshot(conn, date_str: str, category: str, products: list):
    """保存每日品类热销快照"""
    for rank, p in enumerate(products, 1):
        conn.execute("""
            INSERT OR REPLACE INTO product_daily_rank (
                date_str, category, rank, promotion_id, title, image,
                day30_amount, day30_volume, day_amount, day_volume,
                sales, price, market_price, shop_name, brand_name,
                good_comment_rate, aweme_count_30, live_count_30, author_count_30,
                raw_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            date_str, category, rank, p["promotion_id"], p["title"], p["image"],
            p["day30_amount"], p["day30_volume"], p["day_amount"], p["day_volume"],
            p["sales"], p["price"], p["market_price"], p["shop_name"], p["brand_name"],
            p["good_comment_rate"], p["aweme_count_30"], p["live_count_30"], p["author_count_30"],
            json.dumps(p, ensure_ascii=False),
        ))
    conn.commit()


def main():
    conn = get_db()

    # 确保表存在
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS product_daily_rank (
            date_str TEXT, category TEXT, rank INTEGER,
            promotion_id TEXT, title TEXT, image TEXT,
            day30_amount REAL, day30_volume INTEGER,
            day_amount REAL, day_volume INTEGER,
            sales INTEGER, price REAL, market_price INTEGER,
            shop_name TEXT, brand_name TEXT,
            good_comment_rate INTEGER,
            aweme_count_30 INTEGER, live_count_30 INTEGER, author_count_30 INTEGER,
            raw_json TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            PRIMARY KEY (date_str, category, promotion_id)
        );
        CREATE INDEX IF NOT EXISTS idx_product_rank_date ON product_daily_rank(date_str);
        CREATE INDEX IF NOT EXISTS idx_product_rank_cat ON product_daily_rank(date_str, category);
        CREATE INDEX IF NOT EXISTS idx_product_rank_amt ON product_daily_rank(date_str, day30_amount DESC);
    """)
    conn.commit()

    client = ChanmamaClient()
    today = datetime.now(CST).strftime("%Y%m%d")
    yesterday = (datetime.now(CST) - timedelta(days=1)).strftime("%Y%m%d")

    # 检查今天是否已经采集过
    existing = conn.execute(
        "SELECT COUNT(DISTINCT category) FROM product_daily_rank WHERE date_str = ?",
        (yesterday,)
    ).fetchone()[0]
    if existing >= len(CATEGORY_KEYWORDS):
        logger.info("今日(%s)已采集 %d 个品类，跳过", yesterday, existing)
    else:
        logger.info("=" * 60)
        logger.info("开始采集每日品类热销榜 — %s", yesterday)
        logger.info("=" * 60)

    all_category_products = {}

    for category, keywords in CATEGORY_KEYWORDS.items():
        logger.info("\n[%s] 搜索关键词: %s", category, keywords)

        # Step 1: 收集 promotion_ids
        all_pids = []
        seen_pids = set()
        for kw in keywords:
            pids = collect_promotion_ids(client, kw, max_pages=2)
            for p in pids:
                if p["promotion_id"] not in seen_pids:
                    seen_pids.add(p["promotion_id"])
                    all_pids.append(p)
            logger.info("  [%s] key='%s' → %d 商品 (累计 %d)", category, kw, len(pids), len(all_pids))
            time.sleep(0.5)

        logger.info("  [%s] 共收集 %d 个唯一商品", category, len(all_pids))

        # Step 2: 获取销售详情
        details = get_product_details(client, all_pids)

        # Step 3: 排名
        ranked = rank_products(details, top_n=100)
        logger.info("  [%s] Top 3:", category)
        for i, p in enumerate(ranked[:3]):
            logger.info("    %d. %s | 月销%.0f元 | 月量%d",
                        i + 1, p["title"][:40], p["day30_amount"], p["day30_volume"])

        # Step 4: 保存
        save_daily_snapshot(conn, yesterday, category, ranked)
        all_category_products[category] = ranked

        # 品类间延迟
        time.sleep(2)

    # 汇总报告
    print("\n" + "=" * 80)
    print(f"每日品类热销榜 — {yesterday}")
    print("=" * 80)

    total_products = 0
    for category in sorted(all_category_products.keys()):
        products = all_category_products[category]
        top_amt = products[0]["day30_amount"] if products else 0
        print(f"  {category:8s}: {len(products):3d} 商品 | Top1 月销 ¥{top_amt:>12,.0f} | {products[0]['title'][:40] if products else ''}")
        total_products += len(products)

    print(f"\n总计: {total_products} 商品，{len(all_category_products)} 品类")

    # 输出完整 JSON
    output = {
        "date": yesterday,
        "generated_at": datetime.now(CST).isoformat(),
        "categories": {
            cat: [{
                "rank": i + 1,
                "title": p["title"],
                "promotion_id": p["promotion_id"],
                "day30_amount": p["day30_amount"],
                "day30_volume": p["day30_volume"],
                "day_amount": p["day_amount"],
                "sales": p["sales"],
                "price": p["price"],
                "shop_name": p["shop_name"],
                "brand_name": p["brand_name"],
            } for i, p in enumerate(items)]
            for cat, items in all_category_products.items()
        },
    }
    output_path = DATA_DIR / f"hot_rank_{yesterday}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"保存到: {output_path}")

    conn.close()
    return all_category_products


if __name__ == "__main__":
    main()
