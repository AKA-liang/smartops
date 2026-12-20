"""带页面交互的 CDP 网络捕获 — 打开排行页面，模拟点击/切换筛选项，捕获数据 API"""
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
        seen_urls = set()

        async def on_response_received(params):
            resp = params.get("response", {})
            url = resp.get("url", "")
            rid = params.get("requestId")
            if not rid:
                return
            rtype = params.get("type", "")
            if rtype not in ("XHR", "Fetch"):
                return
            if "api-service" not in url and "jx-api" not in url:
                return

            url_key = urlparse(url).path
            if url_key in seen_urls:
                return
            seen_urls.add(url_key)

            try:
                body_result = await cdp.send("Network.getResponseBody", {"requestId": rid})
                body = body_result.get("body", "")

                info = {
                    "url": url,
                    "path": url_key,
                    "query": urlparse(url).query[:200],
                    "status": resp.get("status"),
                    "bodyLen": len(body),
                }
                try:
                    data = json.loads(body)
                    inner = data.get("data", {})
                    info["encrypted"] = isinstance(inner, dict) and inner.get("is_encrypt", False)
                    info["hasList"] = isinstance(inner, dict) and "list" in inner
                    info["listLen"] = len(inner.get("list", [])) if info["hasList"] else 0
                    info["totalCount"] = inner.get("page_info", {}).get("totalCount", "?") if isinstance(inner, dict) else "?"
                    if info["hasList"] and info["listLen"] > 0:
                        info["sampleKeys"] = list(inner["list"][0].keys())[:15]
                        info["sampleTitle"] = str(inner["list"][0].get("title", inner["list"][0].get("nickname", inner["list"][0].get("shop_name", "?"))))[:60]
                except:
                    info["jsonError"] = True

                captured.append(info)
            except Exception:
                pass

        cdp.on("Network.responseReceived", lambda p: asyncio.ensure_future(on_response_received(p)))

        # === 1. 店铺排行页 — 等待 API 加载，然后尝试点击操作 ===
        print("=== 1. 店铺排行 (shopRank) ===")
        await page.goto("https://www.chanmama.com/shopRank", timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(10)  # 等所有 API 加载

        # === 2. 直播排行页 ===
        print("=== 2. 直播排行 (liveRank) ===")
        await page.goto("https://www.chanmama.com/liveRank", timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(10)

        # === 3. 商品排行页 — 尝试切换 tab ===
        print("=== 3. 商品排行 (productRank) ===")
        await page.goto("https://www.chanmama.com/productRank", timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(10)

        # === 4. 达人排行页 ===
        print("=== 4. 达人排行 (bloggerRank) ===")
        await page.goto("https://www.chanmama.com/bloggerRank", timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(10)

        # === 5. 视频排行页 ===
        print("=== 5. 视频排行 (awemeRank) ===")
        await page.goto("https://www.chanmama.com/awemeRank", timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(10)

        # 输出
        print(f"\n{'='*80}")
        print(f"共捕获 {len(captured)} 个唯一 API")

        # 分类输出
        rank_data_apis = [c for c in captured if c.get("hasList") and c["listLen"] > 0]
        encrypted_apis = [c for c in captured if c.get("encrypted")]
        other_apis = [c for c in captured if not c.get("hasList") and not c.get("encrypted")]

        print(f"\n--- 数据 API (有 list) [{len(rank_data_apis)}] ---")
        for c in rank_data_apis:
            enc = " [AES]" if c.get("encrypted") else ""
            title = c.get("sampleTitle", "")
            total_str = str(c.get("totalCount", "?"))
            print(f"  list={c['listLen']:4d} total={total_str:>10s}{enc}  {c['path']}")
            if title:
                print(f"    sample: {title}")
            if c.get("sampleKeys"):
                print(f"    keys: {', '.join(c['sampleKeys'])}")

        print(f"\n--- 加密 API [{len(encrypted_apis)}] ---")
        for c in encrypted_apis:
            print(f"  {c['path']}")

        print(f"\n--- 其他 API [{len(other_apis)}] ---")
        for c in other_apis:
            print(f"  {c['path']}")

        # 保存
        output_path = CAPTURE_DIR / f"rank_apis_{ts}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(captured, f, ensure_ascii=False, indent=2)
        print(f"\n保存到: {output_path}")

        await browser.close()


asyncio.run(main())
