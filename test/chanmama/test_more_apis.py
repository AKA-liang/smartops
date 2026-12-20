"""探索更多 API — 重点关注 board、room、sell 系列"""
import io, sys, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from chanmama_client import ChanmamaClient, APIError

client = ChanmamaClient()

# board 系列 (之前的 checkInit 返回了 AES)
print("=" * 60)
print("Board 系列")
print("=" * 60)
BOARD_TESTS = [
    ("GET", "/v1/board/boot/checkInit", {}),
    ("GET", "/v1/board/boot/checkInit", {"board_type": "1"}),
    ("POST", "/v1/board/boot/checkInit", {}),
    ("GET", "/v1/board/list", {"board_type": "1", "page": 1, "size": 5}),
    ("POST", "/v1/board/list", {"board_type": "1", "page": 1, "size": 5}),
    ("GET", "/v1/board/search", {"keyword": "美妆", "board_type": "1", "page": 1, "size": 5}),
    ("POST", "/v1/board/search", {"keyword": "美妆", "board_type": "1", "page": 1, "size": 5}),
    ("GET", "/v2/board/search", {"keyword": "美妆", "page": 1, "size": 5}),
]

for method, path, params in BOARD_TESTS:
    try:
        if method == "GET":
            data = client.get(path, params=params)
        else:
            data = client.post(path, json_data=params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            enc = " [AES]" if inner.get("is_encrypt") else ""
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", "?")
            print(f"  OK  list={list_len:4d} total={str(total):>10s}{enc}  [{method}] {path}")
            if has_list and list_len > 0:
                keys = list(inner["list"][0].keys())[:10]
                print(f"      keys: {keys}")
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

# room 系列 (直播房间)
print("\n" + "=" * 60)
print("Room 系列")
print("=" * 60)
ROOM_TESTS = [
    ("GET", "/v1/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("POST", "/v1/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v1/room/list", {"page": 1, "size": 5}),
    ("POST", "/v1/room/list", {"page": 1, "size": 5}),
    ("GET", "/v2/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("POST", "/v2/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v5/home/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v1/home/room/search", {"keyword": "美妆", "page": 1, "size": 5}),
]

for method, path, params in ROOM_TESTS:
    try:
        if method == "GET":
            data = client.get(path, params=params)
        else:
            data = client.post(path, json_data=params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            enc = " [AES]" if inner.get("is_encrypt") else ""
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", "?")
            print(f"  OK  list={list_len:4d} total={str(total):>10s}{enc}  [{method}] {path}")
            if has_list and list_len > 0:
                keys = list(inner["list"][0].keys())[:10]
                print(f"      keys: {keys}")
        else:
            print(f"  OK  type={type(inner).__name__} len={len(inner) if isinstance(inner, list) else '?'}  [{method}] {path}")
        time.sleep(0.3)
    except APIError as e:
        print(f"  ERR [{method}] {path}: {e}")
    except Exception as e:
        err = str(e)
        if "404" in err:
            print(f"  404 [{method}] {path}")
        else:
            print(f"  ERR [{method}] {path}: {err[:80]}")

# sell 系列
print("\n" + "=" * 60)
print("Sell 系列 (已知 /v1/sell/config/list 可用)")
print("=" * 60)
SELL_TESTS = [
    ("GET", "/v1/sell/config/list", {}),
    ("GET", "/v1/sell/list", {"page": 1, "size": 5}),
    ("POST", "/v1/sell/list", {"page": 1, "size": 5}),
    ("GET", "/v1/sell/search", {"keyword": "美妆", "page": 1, "size": 5}),
    ("GET", "/v1/sell/shop/list", {"page": 1, "size": 5}),
    ("GET", "/v1/sell/live/list", {"page": 1, "size": 5}),
]

for method, path, params in SELL_TESTS:
    try:
        if method == "GET":
            data = client.get(path, params=params)
        else:
            data = client.post(path, json_data=params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            enc = " [AES]" if inner.get("is_encrypt") else ""
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", "?")
            print(f"  OK  list={list_len:4d} total={str(total):>10s}{enc}  [{method}] {path}")
        elif isinstance(inner, list):
            print(f"  OK  array len={len(inner)}  [{method}] {path}")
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

# Product 系列 (已知 v6 加密，但可能有其他)
print("\n" + "=" * 60)
print("Product 系列（非 v6）")
print("=" * 60)
PROD_TESTS = [
    ("GET", "/v5/home/product/search", {"keyword": "面膜", "page": 1, "size": 5}),
    ("POST", "/v5/home/product/search", {"keyword": "面膜", "page": 1, "size": 5}),
    ("GET", "/v1/product/hot/list", {"page": 1, "size": 5}),
    ("GET", "/v1/product/rank", {"rank_type": "1", "page": 1, "size": 5}),
    ("POST", "/v1/product/rank", {"rank_type": "1", "page": 1, "size": 5}),
]

for method, path, params in PROD_TESTS:
    try:
        if method == "GET":
            data = client.get(path, params=params)
        else:
            data = client.post(path, json_data=params)
        inner = data.get("data", {})
        if isinstance(inner, dict):
            enc = " [AES]" if inner.get("is_encrypt") else ""
            has_list = "list" in inner
            list_len = len(inner.get("list", [])) if has_list else 0
            total = inner.get("page_info", {}).get("totalCount", "?")
            print(f"  OK  list={list_len:4d} total={str(total):>10s}{enc}  [{method}] {path}")
            if has_list and list_len > 0:
                keys = list(inner["list"][0].keys())[:10]
                print(f"      keys: {keys}")
        elif isinstance(inner, list):
            print(f"  OK  array len={len(inner)}  [{method}] {path}")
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
