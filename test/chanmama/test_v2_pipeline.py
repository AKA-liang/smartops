"""快速验证 hot_products_v2 管道 — 只看结果"""
import io, sys, json, time, logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))

from chanmama_client import ChanmamaClient, APIError

logger = logging.getLogger("test_v2")
logging.basicConfig(level=logging.WARNING)  # 减少日志

client = ChanmamaClient()

TEST_CATEGORIES = {
    "美妆护肤": ["美妆", "面膜"],
    "食品饮料": ["零食", "饮料"],
}

for cat, keywords in TEST_CATEGORIES.items():
    print(f"\n=== {cat} ===")

    seen = set()
    all_pids = []
    for kw in keywords:
        for page in range(1, 3):
            try:
                data = client.aweme_search(kw, page=page, size=20, sort_field="like_count", sort_order="desc")
                for a in data.get("data", {}).get("list", []):
                    p = (a.get("product_info", {}) or {})
                    pid = p.get("promotion_id", "")
                    if pid and pid not in seen:
                        seen.add(pid)
                        all_pids.append({"promotion_id": pid, "title": p.get("title", "")})
                page_info = data.get("data", {}).get("page_info", {})
                if page >= page_info.get("totalPage", 0):
                    break
            except:
                break
        time.sleep(0.5)

    # Get details
    ranked = []
    for i, p in enumerate(all_pids):
        try:
            d = client.get("/v1/product/detail", params={"promotion_id": p["promotion_id"]})
            inner = d.get("data", {})
            day30 = float(inner.get("day30_amount") or inner.get("day30_amount_v2") or 0)
            day_amt = float(inner.get("day_amount") or inner.get("day_amount_v2") or 0)
            sales = inner.get("sales") or 0
            ranked.append({
                "pid": p["promotion_id"],
                "title": inner.get("title", p["title"])[:50],
                "day30_amount": day30,
                "day_amount": day_amt,
                "sales": int(sales),
                "price": float(inner.get("discount_price") or inner.get("final_price") or 0),
                "shop": inner.get("shop_name", ""),
                "brand": inner.get("brand_name") or "",
            })
        except:
            pass
        time.sleep(0.25)

    ranked.sort(key=lambda x: x["day30_amount"], reverse=True)

    print(f"  共 {len(all_pids)} 商品，{len(ranked)} 有详情")
    print(f"  {'':-<55}")
    print(f"  {'排名':<4} {'月销售额':>12} {'日销售额':>10} {'价格':>7} {'商品名':<30}")
    print(f"  {'':-<55}")
    for i, p in enumerate(ranked[:15]):
        print(f"  {i+1:<4} ¥{p['day30_amount']:>11,.0f} ¥{p['day_amount']:>9,.0f} ¥{p['price']:>6.0f} {p['title'][:30]}")
    if len(ranked) > 15:
        print(f"  ... +{len(ranked)-15} 更多")
