"""
最终版：全量记录，不设过滤，每个请求直接 append 到 JSONL 文件。
操作完成后直接关闭浏览器窗口即可，无需按 Ctrl+C。
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)
OUT = CAPTURE_DIR / f"final_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.jsonl"
print(f"输出: {OUT}\n")

async def main():
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        page = await context.new_page()

        async def log_request(request):
            url = request.url
            entry = {
                "method": request.method,
                "url": url,
                "headers": dict(request.headers),
                "postData": request.post_data,
                "ts": datetime.now(CST).isoformat(),
            }
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            # 只打印非静态资源
            skip = [".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff", ".ttf", ".wasm", ".mp4", ".webp"]
            if not any(url.endswith(x) for x in skip):
                p = urlparse(url)
                qs = p.query[:120] or "(none)"
                print(f"{request.method} {p.netloc}{p.path[:100]}")
                if qs:
                    print(f"  ?{qs}")

        page.on("request", log_request)

        print("=== 蝉妈妈全量抓包 ===\n")
        print("1. 登录 → 达人搜索(等列表) → 达人详情 → 商品 → 店铺")
        print("2. 操作完毕后，关闭浏览器窗口即可")
        print("3. 日志实时写入文件\n")

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)

        # 等浏览器关闭
        page.on("close", lambda: print("\n浏览器已关闭"))
        try:
            await asyncio.Event().wait()
        except:
            pass
        finally:
            await browser.close()

    # 统计
    urls = set()
    with open(OUT, "r", encoding="utf-8") as f:
        for line in f:
            try:
                u = json.loads(line)["url"]
                if not any(u.endswith(x) for x in [".js", ".css", ".png", ".jpg", ".svg", ".woff", ".ttf", ".wasm", ".mp4"]):
                    urls.add(urlparse(u).path.split("?")[0])
            except:
                pass

    print(f"\n唯一路径 ({len(urls)} 个):")
    for u in sorted(urls):
        print(f"  {u}")

if __name__ == "__main__":
    asyncio.run(main())
