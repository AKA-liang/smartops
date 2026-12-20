r"""
终极方案：你用自己正常启动的 Chrome 操作，脚本通过 CDP 远程连接录制。
完全不影响你的操作，你关不关浏览器都不影响数据保存。

步骤：
1. 关闭所有 Chrome
2. 以调试端口启动 Chrome（打开一个新的命令行运行）：
   "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
   或者 Chrome 快捷方式 → 属性 → 目标后面加 --remote-debugging-port=9222
3. 在新 Chrome 中正常打开 chanmama.com → 登录 → 浏览各个页面
4. 操作完成后，运行本脚本：python capture_cdp_connect.py
5. 脚本连接录制中的 Chrome，获取已发生的所有请求
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)


async def main():
    from playwright.async_api import async_playwright

    print("连接 Chrome DevTools (端口 9222)...")
    print("如果失败，请先启动调试模式 Chrome:")
    print('  chrome.exe --remote-debugging-port=9222')
    print()

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        print("已连接\n")

        all_reqs = []

        # 遍历所有页面，为每个页面启用网络监听
        for context in browser.contexts:
            for page in context.pages:
                cdp = await context.new_cdp_session(page)
                await cdp.send("Network.enable")

                async def on_req(params, _page_url=page.url):
                    req = params["request"]
                    all_reqs.append({
                        "method": req["method"],
                        "url": req["url"],
                        "headers": {k: v for k, v in req.get("headers", {}).items()},
                        "postData": req.get("postData", ""),
                    })

                cdp.on("Network.requestWillBeSent", on_req)
                print(f"监听页面: {page.url}")

        print(f"\n正在导出所有已捕获的网络请求...")
        # 等一下确保回调执行完
        await asyncio.sleep(2)

        # 保存
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        path = CAPTURE_DIR / f"cdp_snapshot_{ts}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(all_reqs, f, ensure_ascii=False, indent=2, default=str)

        # 统计
        from collections import Counter
        domains = Counter()
        paths_list = Counter()
        for r in all_reqs:
            u = urlparse(r["url"])
            domains[u.netloc] += 1
            paths_list[u.path.split("?")[0]] += 1

        print(f"捕获 {len(all_reqs)} 条请求\n")
        print(f"域名分布:")
        for d, c in domains.most_common():
            print(f"  {c:4d}  {d}")

        print(f"\n路径 Top 40:")
        for p, c in paths_list.most_common(40):
            print(f"  {c:4d}  {p}")

        print(f"\n保存到: {path}")

        # 筛选疑似业务 API
        print(f"\n=== 疑似业务 API ===")
        biz_keywords = ["daren", "author", "kol", "product", "goods", "shop", "store", "search", "list", "rank", "detail", "v2", "v3", "graphql", "recommend"]
        for r in all_reqs:
            url = r["url"]
            u = urlparse(url)
            if any(kw in url.lower() for kw in biz_keywords):
                qs = u.query[:120] or "(none)"
                print(f"\n  {r['method']} {u.netloc}{u.path}")
                print(f"  ?{qs}")

        await browser.close()

asyncio.run(main())
