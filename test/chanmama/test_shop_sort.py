"""解决 v2/shop/search 按关键词排序的问题 — 测试所有排序参数"""
import io, sys, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from chanmama_client import ChanmamaClient

client = ChanmamaClient()

# 测试各种排序参数
SORT_TESTS = [
    ("total_amount", "desc"),
    ("total_amount", "asc"),
    ("total_amount_30", "desc"),
    ("total_amount_7", "desc"),
    ("total_volume", "desc"),
    ("total_volume_30", "desc"),
    ("author_count", "desc"),
    ("author_count_30", "desc"),
    ("total_product_num", "desc"),
    ("aweme_count_30", "desc"),
    ("live_count_30", "desc"),
    ("avg_product_commission_rate", "desc"),
    ("score", "desc"),
    ("expr_score", "desc"),
]

print("=== v2/shop/search 排序测试 (keyword=美妆) ===\n")
for field, order in SORT_TESTS:
    try:
        data = client.post("/v2/shop/search", json_data={
            "keyword": "美妆", "page": 1, "size": 3,
            "sort_field": field, "sort_order": order,
        })
        items = data.get("data", {}).get("list", [])
        total = data.get("data", {}).get("page_info", {}).get("totalCount", "?")
        if items:
            name = items[0].get("shop_name", "?")
            # 取对应字段值
            val = items[0].get(field, "N/A")
            print(f"  [{field:30s} {order:4s}] total={str(total):>10s} top1={str(val)[:20]:>20s} | {name[:35]}")
        else:
            print(f"  [{field:30s} {order:4s}] total={str(total):>10s} 无数据")
        time.sleep(0.3)
    except Exception as e:
        print(f"  [{field:30s} {order:4s}] ERROR: {e}")

# 再测试 category_id filter
print("\n=== 按品类过滤 ===")
# 从 product_categories 获取品类 ID
try:
    cats = client.get("/v1/product/categoryV7")
    print(f"  V7 品类: {json.dumps(cats.get('data', []), ensure_ascii=False)[:500]}")
except Exception as e:
    print(f"  V7 error: {e}")

# 尝试用 category_id 过滤店铺
for cat_id in ["1", "2", "3", "4", "5"]:
    try:
        data = client.post("/v2/shop/search", json_data={
            "keyword": "", "category_id": cat_id, "page": 1, "size": 3,
            "sort_field": "total_amount_30", "sort_order": "desc",
        })
        items = data.get("data", {}).get("list", [])
        total = data.get("data", {}).get("page_info", {}).get("totalCount", "?")
        if items:
            name = items[0].get("shop_name", "?")
            print(f"  cat_id={cat_id}: total={total} top1={name}")
        else:
            print(f"  cat_id={cat_id}: total={total} 无数据")
        time.sleep(0.3)
    except Exception as e:
        print(f"  cat_id={cat_id}: {e}")
