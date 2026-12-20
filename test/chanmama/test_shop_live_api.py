"""测试 v2/shop/search 返回数据的完整结构，并探索更多直播/排行 API"""
import io, sys, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from chanmama_client import ChanmamaClient, APIError

client = ChanmamaClient()

# === 1. 深入测试店铺搜索 ===
print("=" * 60)
print("1. v2/shop/search 详细测试")
print("=" * 60)

data = client.post("/v2/shop/search", json_data={"keyword": "美妆", "page": 1, "size": 5})
inner = data.get("data", {})
items = inner.get("list", [])
page_info = inner.get("page_info", {})

print(f"  totalCount: {page_info.get('totalCount', '?'):,}")
print(f"  totalPage: {page_info.get('totalPage', '?')}")
print(f"  page: {page_info.get('page', '?')}")

if items:
    shop = items[0]
    print(f"\n  第一条店铺完整字段:")
    for k, v in shop.items():
        val_str = str(v)[:80]
        print(f"    {k}: {val_str}")

# === 2. 测试店铺排序 ===
print("\n" + "=" * 60)
print("2. 店铺排序测试")
print("=" * 60)

sorts = [
    ("销售额", "total_amount", "desc"),
    ("销量", "total_volume", "desc"),
    ("达人数", "author_count", "desc"),
    ("商品数", "total_product_num", "desc"),
]

for label, field, order in sorts:
    try:
        data = client.post("/v2/shop/search", json_data={
            "keyword": "", "page": 1, "size": 3,
            "sort_field": field, "sort_order": order,
        })
        items = data.get("data", {}).get("list", [])
        if items:
            shop = items[0]
            name = shop.get("shop_name", shop.get("shop_id", "?"))
            amt = shop.get("total_amount", shop.get("total_amount_30", "?"))
            print(f"  [{label}] top1: {name} 金额={amt}")
        time.sleep(0.5)
    except APIError as e:
        print(f"  [{label}] API错误: {e}")

# === 3. 测试更多直播 API 模式 ===
print("\n" + "=" * 60)
print("3. 直播 API 探索")
print("=" * 60)

LIVE_PATTERNS = [
    # 可能的直播 API 模式
    ("GET", "/v1/live/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("POST", "/v1/live/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v1/live/room/list", {"page": 1, "size": 5}),
    ("POST", "/v1/live/room/list", {"page": 1, "size": 5}),
    ("GET", "/v1/live/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("POST", "/v1/live/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v1/live/list", {"page": 1, "size": 5}),
    ("POST", "/v1/live/list", {"page": 1, "size": 5}),
    ("GET", "/v1/home/live/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("POST", "/v1/home/live/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v5/home/live/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("POST", "/v5/home/live/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    # 排行
    ("GET", "/v5/home/author/rank", {"rank_type": "2", "page": 1, "size": 5}),
    ("GET", "/v1/author/rank", {"rank_type": "2", "page": 1, "size": 5}),
    # shop rank
    ("GET", "/v1/shop/rank", {"rank_type": "1", "page": 1, "size": 5}),
    ("POST", "/v1/shop/rank", {"rank_type": "1", "page": 1, "size": 5}),
    ("GET", "/v2/shop/rank", {"rank_type": "1", "page": 1, "size": 5}),
]

for method, path, params in LIVE_PATTERNS:
    try:
        if method == "GET":
            data = client.get(path, params=params)
        else:
            data = client.post(path, json_data=params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", "?")
            print(f"  OK  list={list_len:4d} total={str(total):>10s}  [{method}] {path}")
        elif isinstance(inner, list):
            print(f"  OK  array len={len(inner)}  [{method}] {path}")
        else:
            print(f"  OK  type={type(inner).__name__}  [{method}] {path}")
        time.sleep(0.3)
    except APIError as e:
        if "404" in str(e):
            print(f"  404 [{method}] {path}")
        else:
            print(f"  ERR [{method}] {path}: {e}")
    except Exception as e:
        err_msg = str(e)
        if "404" in err_msg:
            print(f"  404 [{method}] {path}")
        else:
            print(f"  ERR [{method}] {path}: {type(e).__name__}: {err_msg[:60]}")
