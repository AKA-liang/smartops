"""
第八轮：通过 CDP 连接到已打开的 Chrome，录制 HAR 文件。
你只需要在 Chrome 中操作，脚本自动录制所有请求。

使用方式（二选一）：

方式 A — 连接已运行的 Chrome:
  1. 关闭所有 Chrome 窗口
  2. 以调试模式启动 Chrome:
     chrome.exe --remote-debugging-port=9222
  3. 在 Chrome 中打开蝉妈妈并登录
  4. 运行本脚本: python capture_har.py
  5. 脚本连接你的 Chrome，开始录制
  6. 浏览达人/商品/店铺页面
  7. 完成后关闭 Chrome 窗口，脚本自动保存 HAR

方式 B — 脚本启动新浏览器:
  直接运行: python capture_har.py --new
"""

import asyncio
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)


async def main_connect():
    """连接到已有的 Chrome 调试端口"""
    from playwright.async_api import async_playwright

    print("正在连接 Chrome 调试端口 9222...")
    print("如果失败，请先以调试模式启动 Chrome:")
    print('  chrome.exe --remote-debugging-port=9222')
    print()

    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        except Exception as e:
            print(f"连接失败: {e}")
            print("请先启动 Chrome 调试模式")
            return

        contexts = browser.contexts
        if not contexts:
            print("没有找到浏览器上下文，请先在 Chrome 中打开蝉妈妈")
            return

        context = contexts[0]
        pages = context.pages
        if not pages:
            print("没有找到页面")
            return

        page = pages[0]
        print(f"已连接: {page.url}")

        # 启用 CDP Network 域，开始录制
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Network.enable")

        har_entries = []

        async def on_request_will_be_sent(params):
            req = params["request"]
            url = req["url"]
            # 跳过静态资源
            skip = (".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff2", ".woff", ".ico", ".gif", ".ttf", ".wasm", ".mp4")
            if any(url.lower().endswith(x) for x in skip):
                return
            entry = {
                "startedDateTime": datetime.now(CST).isoformat(),
                "request": {
                    "method": req["method"],
                    "url": url,
                    "headers": [{"name": k, "value": v} for k, v in req.get("headers", {}).items()],
                    "postData": req.get("postData", ""),
                },
            }
            har_entries.append(entry)
            qs = urlparse(url).query[:120] or "(none)"
            print(f"▶ {req['method']} {url[:180]}")
            print(f"  QS: {qs}")

        cdp.on("Network.requestWillBeSent", on_request_will_be_sent)

        print()
        print("=" * 60)
        print("录制中... 请在 Chrome 中操作:")
        print("  1. 登录蝉妈妈")
        print("  2. 达人搜索 → 达人详情 → 商品搜索 → 店铺")
        print("  3. 完成后关闭此脚本 (Ctrl+C)")
        print("=" * 60)
        print()

        try:
            await asyncio.Event().wait()
        except:
            pass

        # 保存 HAR 格式
        har = {
            "log": {
                "version": "1.2",
                "creator": {"name": "chanmama-capture", "version": "1.0"},
                "entries": har_entries,
            }
        }
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        path = CAPTURE_DIR / f"har_{ts}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(har, f, ensure_ascii=False, indent=2, default=str)
        print(f"\n保存 {len(har_entries)} 条 → {path}")

        # 唯一 URL 汇总
        urls = set()
        for e in har_entries:
            urls.add(e["request"]["url"][:200])
        print(f"\n唯一 URL ({len(urls)}):")
        for u in sorted(urls):
            print(f"  {u}")

        await browser.close()


async def main_new():
    """启动新浏览器"""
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
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        page = await context.new_page()

        # CDP 网络录制
        cdp = await page.context.new_cdp_session(page)
        await cdp.send("Network.enable")

        har_entries = []

        async def on_request_will_be_sent(params):
            req = params["request"]
            url = req["url"]
            skip = (".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff2", ".woff", ".ico", ".gif", ".ttf", ".wasm", ".mp4")
            if any(url.lower().endswith(x) for x in skip):
                return
            entry = {
                "startedDateTime": datetime.now(CST).isoformat(),
                "request": {
                    "method": req["method"],
                    "url": url,
                    "headers": [{"name": k, "value": v} for k, v in req.get("headers", {}).items()],
                    "postData": req.get("postData", ""),
                },
            }
            har_entries.append(entry)

            # 只显示非埋点请求
            if "analysis" not in url and "hm.baidu" not in url and "sp0.baidu" not in url:
                qs = urlparse(url).query[:150] or "(none)"
                domain = urlparse(url).netloc
                path = urlparse(url).path[:100]
                print(f"\n[{datetime.now(CST).strftime('%H:%M:%S')}] {req['method']} {domain}{path}")
                if qs:
                    print(f"          QS: {qs}")

        cdp.on("Network.requestWillBeSent", on_request_will_be_sent)

        print("=" * 60)
        print("蝉妈妈抓包 V8 - HAR 录制")
        print("=" * 60)
        print("操作流程:")
        print("  1. 登录蝉妈妈")
        print("  2. 达人搜索 → 等列表加载 → 达人详情")
        print("  3. 商品搜索 → 等列表加载")
        print("  4. 店铺搜索 → 等列表加载")
        print("  5. 完成后关闭浏览器窗口")
        print()

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)

        try:
            await asyncio.Event().wait()
        except:
            pass

        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        path = CAPTURE_DIR / f"har_{ts}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"log": {"version": "1.2", "entries": har_entries}}, f, ensure_ascii=False, indent=2, default=str)

        # 统计
        from collections import Counter
        paths = Counter()
        for e in har_entries:
            p = urlparse(e["request"]["url"]).path.split("?")[0]
            paths[p] += 1

        print(f"\n保存 {len(har_entries)} 条 → {path}")
        print(f"\n路径 Top 30:")
        for p, c in paths.most_common(30):
            print(f"  {c:4d}  {p}")

        await browser.close()


if __name__ == "__main__":
    if "--connect" in sys.argv:
        asyncio.run(main_connect())
    else:
        asyncio.run(main_new())
