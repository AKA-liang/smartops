"""测试 v2/shop/search 返回的店铺数据结构，尝试获取店铺商品列表"""
import io, sys, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from chanmama_client import ChanmamaClient, APIError

client = ChanmamaClient()

# 1. 获取几个不同品类的 top 店铺
print("=== Top 店铺（按不同品类）===")
categories_to_test = ["美妆", "穿搭", "零食", "数码", "运动"]

for cat in categories_to_test:
    try:
        data = client.post("/v2/shop/search", json_data={
            "keyword": cat, "page": 1, "size": 3,
            "sort_field": "total_amount", "sort_order": "desc",
        })
        shops = data.get("data", {}).get("list", [])
        for shop in shops:
            name = shop.get("shop_name", "?")
            shop_id = shop.get("shop_id", "")
            amt_30_text = shop.get("total_amount_30_text_cmm_ind", "?")
            print(f"  [{cat}] {name} id={shop_id} amt30={amt_30_text}")
        time.sleep(0.5)
    except APIError as e:
        print(f"  [{cat}] error: {e}")


# 2. 尝试获取店铺商品列表的不同路径模式
print("\n=== 探索店铺商品列表 API ===")
SAMPLE_SHOP = "tnaHrBaL"  # 东方甄选官方旗舰店

SHOP_PRODUCT_TESTS = [
    ("GET", "/v1/shop/product/list", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    ("POST", "/v1/shop/product/list", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    ("GET", "/v2/shop/product/list", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    ("POST", "/v2/shop/product/list", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    ("GET", "/v1/shop/product/search", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    ("POST", "/v1/shop/product/search", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    ("GET", "/v1/shop/{}/product".format(SAMPLE_SHOP), {}),
    ("POST", "/v1/shop/{}/product".format(SAMPLE_SHOP), {}),
    ("GET", "/v5/home/shop/product/search", {"shop_id": SAMPLE_SHOP, "page": 1, "size": 5}),
    # 用 sec_shop_id
    ("GET", "/v1/shop/product/list", {"shop_id": "suPuBDrn", "page": 1, "size": 5}),
    ("POST", "/v1/shop/product/list", {"shop_id": "suPuBDrn", "page": 1, "size": 5}),
    ("GET", "/v2/shop/detail", {"shop_id": SAMPLE_SHOP}),
    ("POST", "/v2/shop/detail", {"shop_id": SAMPLE_SHOP}),
    ("GET", "/v1/shop/detail", {"shop_id": SAMPLE_SHOP}),
    ("POST", "/v1/shop/detail", {"shop_id": SAMPLE_SHOP}),
]

for method, path, params in SHOP_PRODUCT_TESTS:
    try:
        if method == "GET":
            data = client.get(path, params=params)
        else:
            data = client.post(path, json_data=params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", inner.get("totalCount", "?"))
            print(f"  OK  list={list_len:4d} total={str(total):>10s}  [{method}] {path}")
            if has_list and list_len > 0:
                keys = list(inner["list"][0].keys())[:10]
                print(f"      keys: {keys}")
        elif isinstance(inner, list):
            print(f"  OK  array len={len(inner)}  [{method}] {path}")
        elif isinstance(inner, str):
            print(f"  OK  str len={len(inner)}  [{method}] {path}")
        else:
            print(f"  OK  type={type(inner).__name__}  [{method}] {path}")
        time.sleep(0.3)
    except APIError as e:
        print(f"  ERR [{method}] {path}: {e}")
    except Exception as e:
        err = str(e)
        if "404" in err:
            print(f"  404 [{method}] {path}")
        else:
            print(f"  ERR [{method}] {path}: {err[:80]}")
