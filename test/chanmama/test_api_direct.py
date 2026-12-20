"""用 extract_token.py 获取的 session.json 直接测试 API 请求"""
from local_settings import client_identifiers
import io
import json
import sys
import base64
import requests
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

SESSION_PATH = Path(__file__).parent / "capture" / "session.json"

session = json.loads(SESSION_PATH.read_text("utf-8"))
cookies = session["cookies"]
client_headers = {
    **client_identifiers(),
    "x-client-version": "1",
    "x-encrypt-version": "2",
    "x-platform-id": "10000",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Origin": "https://www.chanmama.com",
    "Referer": "https://www.chanmama.com/bloggerRank/",
    **client_headers,
}


def test_api(name, url, params=None, is_base64=False, is_aes=False, is_plain=False):
    print(f"\n{'='*60}")
    print(f"  {name}")
    print(f"  {url}")
    print(f"{'='*60}")

    resp = requests.get(url, params=params or {}, headers=HEADERS, cookies=cookies, timeout=30)
    print(f"  状态: {resp.status_code}  Body: {len(resp.text)} bytes")
    print(f"  Content-Type: {resp.headers.get('content-type', '?')}")

    text = resp.text.strip()
    if not text:
        print("  ❌ 空响应")
        return

    # Try plain JSON
    try:
        data = json.loads(text)
        err = data.get("errCode", data.get("code", 0))
        if err:
            print(f"  ❌ 业务错误: errCode={err} msg={data.get('errMsg', data.get('msg', ''))}")
            return
        if is_plain:
            print(f"  ✅ 明文 JSON: {json.dumps(data, ensure_ascii=False)[:300]}")
        else:
            print(f"  ✅ 明文 JSON (未加密) keys={list(data.keys())}")
        return
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass

    # Try base64
    try:
        decoded = base64.b64decode(text).decode("utf-8")
        data = json.loads(decoded)
        inner = data.get("data", data)
        if isinstance(inner, dict) and "list" in inner:
            items = inner["list"]
            total = inner.get("page_info", {}).get("total", "?")
            print(f"  ✅ Base64 → {len(items)} 条, total={total}")
            if items:
                print(f"  首条: {json.dumps(items[0], ensure_ascii=False)[:200]}")
        elif isinstance(inner, dict) and "is_encrypt" in inner:
            print(f"  ⚠️ AES 加密: is_encrypt=true, encrypted_len={len(inner.get('data',''))}")
        else:
            print(f"  ✅ Base64 解码成功: {json.dumps(data, ensure_ascii=False)[:300]}")
        return
    except Exception:
        pass

    # Raw dump
    print(f"  原始响应 (前300): {text[:300]}")


# === 测试 ===

print("Session Cookies:", list(cookies.keys()))
print("Token-like cookies:", [k for k, v in cookies.items() if len(v) > 80])

# 1. Daren search (base64 expected)
test_api("达人搜索 (v5, base64)",
    "https://api-service.chanmama.com/v5/home/author/search",
    params={"keyword": "美妆", "author_type": "0", "page": "1", "size": "3", "sort_field": "follower_count", "sort_order": "desc"})

# 2. Daren associate (plain expected)
test_api("达人联想词 (v1, plain)",
    "https://api-service.chanmama.com/v1/home/author/associate",
    params={"keyword": "王"}, is_plain=True)

# 3. Product search (AES expected)
test_api("商品搜索 (v6, AES)",
    "https://api-service.chanmama.com/v6/product/search",
    params={"keyword": "面膜", "page": "1", "size": "3"})

# 4. Product associate (plain expected)
test_api("商品联想词 (v2, plain)",
    "https://api-service.chanmama.com/v2/product/associate",
    params={"keyword": "面"}, is_plain=True)
