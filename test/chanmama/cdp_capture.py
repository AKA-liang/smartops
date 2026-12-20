"""
用 CDP Network 域拦截浏览器的网络请求，获取 v6/product/search 的**解密后**的 JSON 响应。
加上店铺、直播 API 测试。
"""
from local_settings import browser_cookies
import io, sys, json, asyncio, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"


async def main():
    from playwright.async_api import async_playwright

    cookies_list = browser_cookies()

    ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context()
        await ctx.add_cookies(cookies_list)
        page = await ctx.new_page()

        # CDP 会话用于获取响应体
        cdp = await ctx.new_cdp_session(page)
        await cdp.send("Network.enable")

        captured_responses = []

        async def on_response_received(params):
            resp = params.get("response", {})
            url = resp.get("url", "")
            if "api-service" not in url:
                return
            rid = params.get("requestId")
            if not rid:
                return
            # 只捕获业务 API
            path = urlparse(url).path
            if any(kw in path for kw in ["product/search", "author/search", "aweme/search",
                                           "shop", "live", "rank", "list", "hot",
                                           "day30", "card/list"]):
                try:
                    body_result = await cdp.send("Network.getResponseBody", {"requestId": rid})
                    body = body_result.get("body", "")
                    captured_responses.append({
                        "url": url,
                        "path": path,
                        "body": body[:3000],  # 截断长响应
                        "bodyLen": len(body),
                        "status": resp.get("status"),
                    })
                except Exception:
                    pass

        cdp.on("Network.responseReceived", lambda p: asyncio.ensure_future(on_response_received(p)))

        # 访问商品排行页面触发 API
        print("访问商品搜索页面...")
        await page.goto("https://www.chanmama.com/productRank?keyword=%E9%9D%A2%E8%86%9C", timeout=30000)
        await asyncio.sleep(8)

        # 也访问达人排行
        print("访问达人排行页面...")
        await page.goto("https://www.chanmama.com/bloggerRank?keyword=%E7%BE%8E%E5%A6%86", timeout=30000)
        await asyncio.sleep(8)

        # 访问直播排行
        print("访问直播页面...")
        await page.goto("https://www.chanmama.com/liveRank", timeout=30000)
        await asyncio.sleep(8)

        # 访问店铺排行
        print("访问店铺页面...")
        await page.goto("https://www.chanmama.com/shopRank", timeout=30000)
        await asyncio.sleep(8)

        # 分析结果
        print(f"\n捕获 {len(captured_responses)} 个 API 响应")

        # 按路径分组，检查解密状态
        for cr in captured_responses:
            body = cr["body"]
            try:
                data = json.loads(body)
                inner = data.get("data", {})
                encrypted = isinstance(inner, dict) and inner.get("is_encrypt")
                has_list = isinstance(inner, dict) and "list" in inner
                list_len = len(inner.get("list", [])) if has_list else 0
                total = inner.get("page_info", {}).get("totalCount", "?") if isinstance(inner, dict) else "?"
                status = f"list={list_len} total={total}"
                if encrypted:
                    status += " [ENCRYPTED]"
                else:
                    status += " [PLAIN]"
                print(f"  {status:30s} {cr['path']}")
                # 如果是明文的且是商品搜索，打印 sample
                if has_list and not encrypted and "product" in cr["path"]:
                    item = inner["list"][0]
                    print(f"    Keys: {list(item.keys())[:15]}")
                    print(f"    Title: {item.get('title', item.get('product_name', '?'))[:80]}")
            except json.JSONDecodeError:
                print(f"  {'(non-JSON)':30s} {cr['path']}")

        # 保存
        output_path = CAPTURE_DIR / f"cdp_capture_{ts}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(captured_responses, f, ensure_ascii=False, indent=2)
        print(f"\n保存到: {output_path}")

        await browser.close()


asyncio.run(main())
