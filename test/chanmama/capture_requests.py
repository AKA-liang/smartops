"""
抓包工具：用 Playwright 打开蝉妈妈，录制所有 API 请求。
你可以手动登录和浏览（达人搜索、商品浏览等），脚本会自动捕获所有 XHR/Fetch 请求。
按 Ctrl+C 退出时，自动保存抓包数据到 capture/ 目录。
"""

import asyncio
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

# 北京时间
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"


def bj_now() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


async def main():
    CAPTURE_DIR.mkdir(exist_ok=True)

    captured_requests = []

    async def on_request(request):
        """捕获所有发出的请求"""
        url = request.url
        # 只关注 API 请求，过滤掉静态资源
        if any(skip in url for skip in [".js", ".css", ".png", ".jpg", ".svg", ".woff", ".ico", ".gif"]):
            return

        req_info = {
            "type": "request",
            "url": url,
            "method": request.method,
            "headers": dict(request.headers),
            "post_data": request.post_data,
            "timestamp": bj_now(),
        }
        captured_requests.append(req_info)

        if "api" in url.lower() or "graphql" in url.lower() or "chanmama" in url.lower():
            print(f"\n[{bj_now()}] REQ {request.method} {url[:120]}")

    async def on_response(response):
        """捕获响应"""
        url = response.url
        if any(skip in url for skip in [".js", ".css", ".png", ".jpg", ".svg", ".woff", ".ico", ".gif"]):
            return

        try:
            body = await response.text()
            body = body[:10000]  # 截断过长响应
        except Exception:
            body = "[binary/stream — unable to capture]"

        resp_info = {
            "type": "response",
            "url": url,
            "status": response.status,
            "headers": dict(response.headers),
            "body": body,
            "timestamp": bj_now(),
        }
        captured_requests.append(resp_info)

        if "api" in url.lower() or "graphql" in url.lower() or "chanmama" in url.lower():
            print(f"[{bj_now()}] RES {response.status} {url[:120]}")

    print("=" * 60)
    print("蝉妈妈 API 抓包工具")
    print("=" * 60)
    print()
    print("使用说明:")
    print("1. 浏览器打开后，手动导航到 https://www.chanmama.com")
    print("2. 登录你的付费账号")
    print("3. 浏览达人搜索、达人详情、商品等页面")
    print("4. 操作完成后，回到终端按 Ctrl+C 退出")
    print("5. 脚本会自动保存抓包数据")
    print()

    # 检查 Playwright
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("请先安装 Playwright: pip install playwright && playwright install chromium")
        sys.exit(1)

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

        # 注入反检测脚本
        await context.add_init_script("""
            // 覆盖 webdriver 检测
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            // 模拟 chrome 对象
            window.chrome = { runtime: {}, loadTimes: function() {}, csi: function() {} };
            // 覆盖 permissions
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                Promise.resolve({state: Notification.permission}) :
                originalQuery(parameters)
            );
            // 覆盖 plugins
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['zh-CN', 'zh']
            });
        """)

        page = await context.new_page()

        # 注册网络监听
        page.on("request", on_request)
        page.on("response", on_response)

        # 打开蝉妈妈
        print(f"[{bj_now()}] 正在打开蝉妈妈...")
        await page.goto("https://www.chanmama.com", wait_until="domcontentloaded", timeout=30000)
        print(f"[{bj_now()}] 页面已加载。请手动登录并浏览。")

        print()
        print("===== 开始抓包（API 请求会实时显示）=====")
        print("按 Ctrl+C 停止并保存...")
        print()

        try:
            # 等待用户手动操作（无限等待直到 Ctrl+C）
            await asyncio.Event().wait()
        except KeyboardInterrupt:
            pass
        except asyncio.CancelledError:
            pass

        print(f"\n\n正在保存抓包数据...")
        print(f"共捕获 {len(captured_requests)} 条记录")

        # 按不同类型分类保存
        api_requests = [r for r in captured_requests if "api" in r.get("url", "").lower() and r["type"] == "request"]
        api_responses = [r for r in captured_requests if "api" in r.get("url", "").lower() and r["type"] == "response"]

        # 保存完整抓包
        dump_path = CAPTURE_DIR / f"capture_full_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.json"
        with open(dump_path, "w", encoding="utf-8") as f:
            json.dump(captured_requests, f, ensure_ascii=False, indent=2, default=str)
        print(f"完整抓包: {dump_path} ({len(captured_requests)} 条)")

        # 提取 API 摘要
        summary = []
        for req in api_requests:
            url = req["url"]
            # 找匹配的响应
            matching_resp = next(
                (r for r in api_responses if r["url"] == url),
                None,
            )
            summary.append({
                "method": req["method"],
                "url": url,
                "headers": req.get("headers", {}),
                "post_data": req.get("post_data"),
                "status": matching_resp["status"] if matching_resp else None,
                "response_body": matching_resp["body"][:5000] if matching_resp else None,
            })

        summary_path = CAPTURE_DIR / f"api_summary_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
        print(f"API 摘要: {summary_path} ({len(summary)} 个 API 请求)")

        # 提取唯一的 API endpoint 列表
        from urllib.parse import urlparse

        endpoints = set()
        for s in summary:
            parsed = urlparse(s["url"])
            # 取路径（去掉 query string）
            path = parsed.path.rstrip("/")
            if path:
                endpoints.add(f"{s['method']} {path}")

        print(f"\n发现的 API Endpoints ({len(endpoints)} 个):")
        for ep in sorted(endpoints):
            print(f"  {ep}")

        await browser.close()
        print("\n完成。")


if __name__ == "__main__":
    asyncio.run(main())
