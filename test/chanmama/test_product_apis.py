"""测试产品详情相关的 API — 找到有销量/排名的非加密端点"""
import io, sys, json, time
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from chanmama_client import ChanmamaClient, APIError

client = ChanmamaClient()

# 从 hot_products.json 加载一些 promotion_id
data_dir = Path(__file__).parent / "data"
hot_path = data_dir / "hot_products.json"
sample_pids = []
if hot_path.exists():
    products = json.loads(hot_path.read_text("utf-8"))
    # 每个品类取一个
    for cat, items in products.get("categories", {}).items():
        if items:
            sample_pids.append((cat, items[0]["promotion_id"]))
    print(f"加载了 {len(sample_pids)} 个 sample promotion_ids\n")

# 测试不同产品详情 API
print("=" * 60)
print("产品详情 API 探索")
print("=" * 60)

PRODUCT_DETAIL_TESTS = [
    # promotion_id 查询
    ("GET", "/v1/product/detail", {"promotion_id": ""}),
    ("GET", "/v2/product/detail", {"promotion_id": ""}),
    ("GET", "/v1/product/info", {"promotion_id": ""}),
    ("POST", "/v1/product/info", {"promotion_id": ""}),
    # 商品分析（已知的一些）
    ("GET", "/v1/product/new/card/chart", {"promotion_id": "", "date_start": "2026-06-14", "date_end": "2026-06-14"}),
    ("GET", "/v1/product/new/aweme/chart", {"promotion_id": "", "date_start": "2026-06-14", "date_end": "2026-06-14"}),
    # 店铺商品
    ("POST", "/v1/shop/product/list", {"shop_id": "tnaHrBaL", "page": 1, "size": 5}),
    ("GET", "/v1/shop/product/list", {"shop_id": "tnaHrBaL", "page": 1, "size": 5}),
    # 热销榜
    ("GET", "/v1/product/hot/list", {"page": 1, "size": 5}),
    ("POST", "/v1/product/hot/list", {"page": 1, "size": 5}),
    ("GET", "/v1/product/hotSaleRank", {"page": 1, "size": 5}),
    ("GET", "/v1/product/salesRank", {"page": 1, "size": 5}),
    # 品类榜
    ("GET", "/v1/product/category/rank", {"category_id": "1", "page": 1, "size": 5}),
    ("POST", "/v1/product/category/rank", {"category_id": "1", "page": 1, "size": 5}),
]

for method, path, params in PRODUCT_DETAIL_TESTS:
    # 对于需要 promotion_id 的，用真实 ID
    test_params = dict(params)
    if "promotion_id" in test_params and not test_params["promotion_id"] and sample_pids:
        test_params["promotion_id"] = sample_pids[0][1]

    try:
        if method == "GET":
            data = client.get(path, params=test_params)
        else:
            data = client.post(path, json_data=test_params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            enc = " [AES]" if inner.get("is_encrypt") else ""
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", "?")
            # 非列表字段
            non_list_keys = [k for k in inner.keys() if k not in ("list", "page_info", "is_encrypt")][:15]
            print(f"  OK  list={list_len:4d} total={str(total):>10s}{enc}  [{method}] {path}")
            if non_list_keys:
                print(f"      fields: {non_list_keys}")
        elif isinstance(inner, list):
            print(f"  OK  array len={len(inner)}  [{method}] {path}")
            if inner:
                print(f"      keys: {list(inner[0].keys())[:12] if isinstance(inner[0], dict) else 'scalar'}")
        else:
            val_preview = str(inner)[:100]
            print(f"  OK  type={type(inner).__name__} val={val_preview}  [{method}] {path}")
        time.sleep(0.3)
    except APIError as e:
        print(f"  ERR [{method}] {path}: {e}")
    except Exception as e:
        err = str(e)
        if "404" in err:
            print(f"  404 [{method}] {path}")
        else:
            print(f"  ERR [{method}] {path}: {err[:80]}")
