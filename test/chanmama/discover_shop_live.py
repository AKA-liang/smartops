"""用 Playwright CDP 捕获 shopRank 和 liveRank 页面加载的 API"""
from local_settings import browser_cookies
import io, sys, json, asyncio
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

        cdp = await ctx.new_cdp_session(page)
        await cdp.send("Network.enable")

        captured = []
        seen = set()

        async def on_response_received(params):
            resp = params.get("response", {})
            url = resp.get("url", "")
            rid = params.get("requestId")
            if not rid:
                return
            path = urlparse(url).path
            # 只捕获 XHR/fetch 调用的业务 API
            rtype = params.get("type", "")
            if rtype not in ("XHR", "Fetch"):
                return
            if "api-service" not in url and "jx-api" not in url:
                return
            if path in seen:
                return
            seen.add(path)

            try:
                body_result = await cdp.send("Network.getResponseBody", {"requestId": rid})
                body = body_result.get("body", "")

                info = {
                    "path": path,
                    "query": urlparse(url).query[:150],
                    "method": resp.get("requestHeaders", {}).get(":method", "GET") if "requestHeaders" in resp else "?",
                    "status": resp.get("status"),
                    "bodyLen": len(body),
                }
                # Try to parse
                try:
                    data = json.loads(body)
                    inner = data.get("data", {})
                    info["encrypted"] = isinstance(inner, dict) and inner.get("is_encrypt", False)
                    info["hasList"] = isinstance(inner, dict) and "list" in inner
                    info["listLen"] = len(inner.get("list", [])) if info["hasList"] else 0
                    info["totalCount"] = inner.get("page_info", {}).get("totalCount", "?") if isinstance(inner, dict) else "?"
                except:
                    info["jsonError"] = True

                captured.append(info)
            except Exception:
                pass

        cdp.on("Network.responseReceived", lambda p: asyncio.ensure_future(on_response_received(p)))

        # 访问各个排行页面
        pages_to_visit = [
            ("店铺排行", "https://www.chanmama.com/shopRank"),
            ("直播排行", "https://www.chanmama.com/liveRank"),
            ("商品排行", "https://www.chanmama.com/productRank"),
            ("达人排行", "https://www.chanmama.com/bloggerRank"),
            ("视频排行", "https://www.chanmama.com/awemeRank"),
        ]

        for name, url in pages_to_visit:
            print(f"访问: {name} ({url})")
            try:
                await page.goto(url, timeout=20000, wait_until="domcontentloaded")
                await asyncio.sleep(8)  # 等 API 加载完
            except Exception as e:
                print(f"  超时/错误: {e}")

        # 输出
        print(f"\n捕获 {len(captured)} 个唯一 API:")

        for c in captured:
            enc = " [AES]" if c.get("encrypted") else ""
            lst = f" list={c['listLen']} total={c['totalCount']}" if c.get("hasList") else ""
            print(f"  {c['status']:3d} [{c['method']}]{enc}{lst}  {c['path']}")

        # 保存
        output_path = CAPTURE_DIR / f"shop_live_apis_{ts}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(captured, f, ensure_ascii=False, indent=2)
        print(f"\n保存到: {output_path}")

        await browser.close()


asyncio.run(main())
