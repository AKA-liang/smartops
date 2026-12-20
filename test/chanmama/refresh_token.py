"""
打开浏览器 → 在浏览器中手动登录蝉妈妈 → 自动检测并提取 Cookie 保存到 session.json
"""
from local_settings import client_identifiers
import io, sys, json, time, base64
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from pathlib import Path

SESSION_FILE = Path(__file__).parent / "capture" / "session.json"


def main():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, args=["--start-maximized"])
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
        )
        page = context.new_page()
        page.goto("https://www.chanmama.com/login")

        print("=" * 60)
        print("请在浏览器中完成登录（已有 5 分钟超时）")
        print("脚本会自动检测 LOGIN-TOKEN-FORSNS Cookie...")
        print("=" * 60)

        for i in range(300):
            browser_cookies = context.cookies()
            token_cookie = next((c for c in browser_cookies if c["name"] == "LOGIN-TOKEN-FORSNS"), None)

            if token_cookie:
                token = token_cookie["value"]
                parts = token.split(".")
                if len(parts) >= 2:
                    payload = parts[1] + "=" * (4 - len(parts[1]) % 4)
                    try:
                        data = json.loads(base64.urlsafe_b64decode(payload))
                        exp = data.get("exp", 0)
                        if exp > time.time():
                            exp_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(exp))
                            days = (exp - time.time()) / 86400
                            print(f"\n检测到有效 Token！过期时间: {exp_str} ({days:.1f}天后)")
                            break
                        else:
                            if i % 30 == 0:
                                print("Token 已过期，请重新登录...")
                    except:
                        pass

            if i % 6 == 0:
                sys.stdout.write(f"\r等待登录... {i}s / 300s")
                sys.stdout.flush()
            time.sleep(1)
        else:
            print("\n超时！未检测到登录")
            browser.close()
            return

        # 提取所有 cookies
        browser_cookies = context.cookies()
        cookies = {c["name"]: c["value"] for c in browser_cookies}
        print(f"提取到 {len(cookies)} 个 Cookie: {list(cookies.keys())}")

        # Headers 硬编码
        client_headers = {
            **client_identifiers(),
            "x-client-version": "1",
            "x-encrypt-version": "2",
            "x-platform-id": "10000",
        }

        # 验证：测试达人搜索 API
        print("\n验证 Token...")
        import requests
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://www.chanmama.com",
            "Referer": "https://www.chanmama.com/bloggerRank/",
            **client_headers,
        }
        r = requests.get(
            "https://api-service.chanmama.com/v5/home/author/search",
            params={"keyword": "美妆", "page": "1", "size": "1"},
            headers=headers, cookies=cookies, timeout=15,
        )
        data = r.json()
        valid = data.get("errCode") == 0
        if valid:
            author = data["data"]["list"][0]
            print(f"Token 有效！达人搜索测试: {author['nickname']}")
        else:
            print(f"Token 无效: errCode={data.get('errCode')} {data.get('errMsg', '')}")

        # 保存
        session = {
            "cookies": cookies,
            "client_headers": client_headers,
            "verified": valid,
        }
        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump(session, f, ensure_ascii=False, indent=2)

        print(f"\nSession 保存到: {SESSION_FILE}")
        print("可以关闭浏览器窗口")
        time.sleep(3)
        browser.close()


main()
