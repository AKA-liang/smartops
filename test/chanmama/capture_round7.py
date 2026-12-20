"""
第七轮：用 Playwright page.route() 拦截所有网络请求。
这是 Playwright 原生 API，不依赖 JS hook，SPA 路由切换也生效。
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)

OUT = CAPTURE_DIR / f"round7_route_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.json"

captured = []


def is_static(url: str) -> bool:
    s = [".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff2", ".woff", ".ico", ".gif", ".ttf", ".wasm", ".mp4", ".webp"]
    return any(url.lower().endswith(x) for x in s)


def bj():
    return datetime.now(CST).strftime("%H:%M:%S")


async def handle_route(route):
    """拦截所有请求"""
    req = route.request
    url = req.url

    if not is_static(url):
        info = {
            "method": req.method,
            "url": url,
            "headers": dict(req.headers),
            "postData": req.post_data,
        }
        qs = urlparse(url).query[:120] or "(none)"
        print(f"\n[{bj()}] {req.method} {url[:180]}\n          QS: {qs}")
        captured.append(info)

    await route.continue_()


async def main():
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--no-sandbox"])
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )

        page = await context.new_page()

        # 关键：route 从底层拦截，SPA 路由也生效
        await page.route("**/*", handle_route)

        print("=" * 60)
        print("蝉妈妈抓包 V7 - page.route() 全量拦截")
        print("=" * 60)
        print("1. 登录 → 达人搜索(等列表) → 达人详情 → 商品 → 店铺")
        print("2. 等每个页面数据加载完成再切走")
        print("3. 完成后关闭浏览器窗口")
        print()

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)

        try:
            await asyncio.Event().wait()
        except:
            pass

        # 保存
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(captured, f, ensure_ascii=False, indent=2, default=str)

        # 统计
        from collections import Counter
        paths = Counter()
        for r in captured:
            p = urlparse(r["url"]).path.split("?")[0]
            paths[p] += 1

        print(f"\n捕获 {len(captured)} 条, 保存到 {OUT}")
        print(f"\n路径 Top 30:")
        for p, c in paths.most_common(30):
            print(f"  {c:4d}  {r['method'] if 'r' in dir() else ''} {p}")

        await browser.close()

asyncio.run(main())
