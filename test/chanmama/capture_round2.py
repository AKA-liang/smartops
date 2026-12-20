"""
第二轮精确抓包：等你登录后，定向捕获达人/商品/店铺相关 API 请求。
按 S 键保存当前捕获快照，按 Ctrl+C 退出并保存所有数据。
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"


def bj_now() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


async def main():
    CAPTURE_DIR.mkdir(exist_ok=True)

    captured: list[dict] = []
    logged_in = False

    async def on_request(request):
        url = request.url
        # 过滤静态资源
        skip_exts = [".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff", ".woff2", ".ico", ".gif", ".ttf", ".wasm", ".mp4"]
        if any(url.endswith(ext) for ext in skip_exts):
            return

        headers = {k.lower(): v for k, v in request.headers.items()}
        req_info = {
            "type": "request",
            "url": url,
            "method": request.method,
            "headers": headers,
            "post_data": request.post_data,
            "timestamp": bj_now(),
        }

        # 标注 API 请求
        if "api" in url and "chanmama" in url:
            captured.append(req_info)
            qs = urlparse(url).query[:120] if urlparse(url).query else "(无参数)"
            print(f"\n[{bj_now()}] ▶ {request.method} {url[:150]}")
            print(f"          Query: {qs}")

    async def on_response(response):
        url = response.url
        skip_exts = [".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff", ".woff2", ".ico", ".gif", ".ttf", ".wasm", ".mp4"]
        if any(url.endswith(ext) for ext in skip_exts):
            return

        if not ("api" in url and "chanmama" in url):
            return

        try:
            body_raw = await response.text()
            body = body_raw[:8000]
        except Exception:
            body = "[无法读取]"

        resp_info = {
            "type": "response",
            "url": url,
            "status": response.status,
            "headers": {k.lower(): v for k, v in response.headers.items()},
            "body": body,
            "timestamp": bj_now(),
        }
        captured.append(resp_info)

        # 检测登录状态
        nonlocal logged_in
        if not logged_in:
            try:
                data = json.loads(body_raw) if body_raw else {}
                if data.get("errCode") == 0:
                    logged_in = True
                    print(f"\n{'='*50}")
                    print(f"[{bj_now()}] ✅ 检测到登录成功!")
                    print(f"{'='*50}")
                    print("现在请导航到达人搜索页面 (https://www.chanmama.com/daren)")
                    print("搜索达人 → 点击达人进入详情页 → 浏览商品/店铺等")
                    print(f"{'='*50}\n")
            except Exception:
                pass

        # 判断响应是否加密
        try:
            data = json.loads(body_raw) if body_raw else {}
            if data.get("data", {}).get("is_encrypt"):
                print(f"[{bj_now()}] 🔒 加密响应 {response.status} {url[:120]}")
            elif data.get("errCode") == 0:
                keys = list(data.get("data", {}).keys()) if isinstance(data.get("data"), dict) else []
                print(f"[{bj_now()}] ✓ {response.status} {url[:120]}  keys={keys}")
            else:
                print(f"[{bj_now()}] ✗ {response.status} errCode={data.get('errCode')} {url[:120]}")
        except Exception:
            print(f"[{bj_now()}] ◌ {response.status} {url[:120]}")

    print("=" * 60)
    print("蝉妈妈 API 精确抓包 (第二轮)")
    print("=" * 60)
    print()
    print("脚本会自动检测登录状态，登录后请操作以下页面:")
    print("  1. 达人搜索: https://www.chanmama.com/daren (搜索 + 翻页)")
    print("  2. 达人详情: 点击任意达人进入详情页")
    print("  3. 商品搜索: https://www.chanmama.com/product")
    print("  4. 店铺搜索: https://www.chanmama.com/shop")
    print()
    print("=== 开始 ===")

    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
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
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh'] });
        """)

        page = await context.new_page()
        page.on("request", on_request)
        page.on("response", on_response)

        print(f"[{bj_now()}] 正在打开蝉妈妈...")
        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)
        print(f"[{bj_now()}] 请登录你的账号。登录成功后脚本会自动检测。")

        try:
            await asyncio.Event().wait()
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        except Exception as e:
            print(f"\n[{bj_now()}] 异常: {e}")

        # 保存
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        api_only = [r for r in captured if "api" in r["url"]]

        save_path = CAPTURE_DIR / f"round2_{ts}.json"
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(captured, f, ensure_ascii=False, indent=2, default=str)
        print(f"\n保存 {len(captured)} 条记录 → {save_path}")

        # 提取 API 摘要
        urls = set()
        for r in api_only:
            p = urlparse(r["url"])
            urls.add(f"{r['method']} {p.scheme}://{p.netloc}{p.path}")
        print(f"\n唯一 API 路径 ({len(urls)} 个):")
        for u in sorted(urls):
            print(f"  {u}")

        await browser.close()
        print("完成。")


asyncio.run(main())
