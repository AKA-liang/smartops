"""
打开浏览器 → 你手动登录蝉妈妈 → 脚本自动提取 Token 和 headers 保存到本地。
"""
import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

TOKEN_FILE = Path(__file__).parent / "capture" / "session.json"


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--start-maximized"],
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
        )
        page = await context.new_page()

        print("=" * 60)
        print("请在浏览器中打开 chanmama.com 并完成登录")
        print("登录成功后回到终端按 Enter")
        print("=" * 60)

        await page.goto("https://www.chanmama.com/login")
        input()

        # 提取所有 Cookie
        cookies = await context.cookies()
        print(f"\n提取到 {len(cookies)} 个 Cookie")

        token = None
        cookie_dict = {}
        for c in cookies:
            cookie_dict[c["name"]] = c["value"]
            if c["name"] == "token":
                token = c["value"]
                print(f"Token: {token[:50]}...")

        if not token:
            print("Warning: 未找到 token Cookie")
            print(f"Cookie 列表: {list(cookie_dict.keys())}")

        # 抓取一个 API 请求来获取 client headers
        print("\n拦截 API 请求获取 x-client-* 头...")
        client_headers = {}

        async def on_request(request):
            nonlocal client_headers
            if client_headers:
                return
            headers = request.headers
            if "x-client-hash" in headers:
                for k in ("x-client-hash", "x-client-id", "x-client-version", "x-encrypt-version", "x-platform-id"):
                    if k in headers:
                        client_headers[k] = headers[k]
                print(f"获取到客户端头: {client_headers}")

        page.on("request", on_request)

        print("\n请随便点一个页面触发 API 请求（如达人搜索页）...")
        print("看到 '获取到客户端头' 后按 Enter")
        input()

        # 保存
        session = {
            "cookies": cookie_dict,
            "token": token,
            "client_headers": client_headers,
        }
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            json.dump(session, f, ensure_ascii=False, indent=2)

        print(f"\nSession 保存到: {TOKEN_FILE}")
        print("现在可以关闭浏览器了")
        await page.close()
        await context.close()
        await browser.close()


asyncio.run(main())
