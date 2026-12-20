"""
第三轮：不设任何过滤，捕获所有非静态的网络请求。
使用 CDP Network 域直接监听，避免 Playwright 高层的过滤问题。
"""

import asyncio
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)

STATIC_EXT = re.compile(r"\.(js|css|png|jpg|jpeg|svg|woff2?|ico|gif|ttf|wasm|mp4|webp|map)(\?|$)")
STATIC_DOMAINS = {"cdn-static.chanmama.com", "cdn-images.chanmama.com"}


def is_static(url: str) -> bool:
    """判断是否是静态资源"""
    p = urlparse(url)
    if p.netloc in STATIC_DOMAINS:
        return True
    if STATIC_EXT.search(p.path):
        return True
    return False


def bj_now():
    return datetime.now(CST).strftime("%H:%M:%S")


async def main():
    all_logs = []

    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )

        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
            ),
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )

        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            window.chrome = { runtime: {}, loadTimes: function() {}, csi: function() {} };
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        """)

        page = await context.new_page()

        # 使用 CDP session 直接监听网络
        cdp = await page.context.new_cdp_session(page)

        async def handle_request(params):
            url = params.get("request", {}).get("url", "")
            if is_static(url):
                return
            method = params.get("request", {}).get("method", "")
            headers = params.get("request", {}).get("headers", {})
            post_data = params.get("request", {}).get("postData", "")

            log = {
                "type": "request",
                "url": url,
                "method": method,
                "headers": headers,
                "postData": post_data,
                "requestId": params.get("requestId", ""),
                "timestamp": params.get("timestamp", 0),
            }
            all_logs.append(log)

            qs = urlparse(url).query[:150] if urlparse(url).query else ""
            print(f"[{bj_now()}] ▶ {method} {url[:180]}")
            if qs:
                print(f"          QS: {qs[:180]}")

        async def handle_response(params):
            url = params.get("response", {}).get("url", "")
            if is_static(url):
                return
            status = params.get("response", {}).get("status", 0)
            headers = params.get("response", {}).get("headers", {})

            # 尝试获取响应体
            body = ""
            try:
                result = await cdp.send("Network.getResponseBody", {
                    "requestId": params.get("requestId", "")
                })
                body = result.get("body", "")[:8000]
            except Exception:
                body = "[binary/base64]"

            log = {
                "type": "response",
                "url": url,
                "status": status,
                "headers": headers,
                "body": body,
                "requestId": params.get("requestId", ""),
                "timestamp": params.get("timestamp", 0),
            }
            all_logs.append(log)

            # 判断是否加密
            try:
                data = json.loads(body or "{}")
                if data.get("data", {}).get("is_encrypt"):
                    enc_data = data["data"].get("data", "")[:80]
                    print(f"[{bj_now()}] 🔒 ENCRYPTED {status} {url[:120]} → {enc_data}...")
                elif data.get("errCode") == 0:
                    keys = list(data.get("data", {}).keys()) if isinstance(data.get("data"), dict) else []
                    print(f"[{bj_now()}] ✓ OK {status} {url[:120]} keys={keys}")
                else:
                    ec = data.get("errCode", "?")
                    print(f"[{bj_now()}] ✗ {status} errCode={ec} {url[:120]}")
            except Exception:
                print(f"[{bj_now()}] ◌ {status} {url[:120]}")

        await cdp.send("Network.enable")
        cdp.on("Network.requestWillBeSent", handle_request)
        cdp.on("Network.responseReceived", handle_response)

        print("=" * 60)
        print("蝉妈妈 API 抓包 (第三轮 — CDP 全量监听)")
        print("=" * 60)
        print()
        print("1. 登录你的账号")
        print("2. 逐个进入: 达人搜索 → 达人详情 → 商品搜索 → 店铺")
        print("3. 每个页面等待列表加载完成")
        print("4. 回到终端按 Ctrl+C")
        print()

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)
        print(f"[{bj_now()}] 已打开登录页，请登录后导航到各个业务页面。\n")

        try:
            await asyncio.Event().wait()
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass

        # 保存
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        save_path = CAPTURE_DIR / f"round3_cdp_{ts}.json"
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(all_logs, f, ensure_ascii=False, indent=2, default=str)

        # 统计
        domains = {}
        for log in all_logs:
            if log["type"] == "request":
                d = urlparse(log["url"]).netloc
                domains[d] = domains.get(d, 0) + 1

        print(f"\n保存 {len(all_logs)} 条 → {save_path}")
        print(f"\n域名分布:")
        for d, c in sorted(domains.items(), key=lambda x: -x[1]):
            print(f"  {c:4d}  {d}")

        await browser.close()


asyncio.run(main())
