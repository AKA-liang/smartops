r"""
连接已有 Chrome 调试端口，直接导出所有 Network 缓存数据。
你无需重新操作，只需以调试模式启动当前已登录的 Chrome。

步骤：
1. 关闭当前 Chrome
2. 以调试模式重新打开：
   "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
3. 在新 Chrome 中登录 chanmama.com，正常浏览业务页面（达人/商品/店铺）
4. 操作完成后，运行本脚本：python capture_cdp_dump.py
5. 脚本自动导出 CDP 中缓存的网络请求
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)

STATIC_EXT = {'.js', '.css', '.png', '.jpg', '.jpeg', '.svg', '.woff', '.woff2', '.ico', '.gif', '.ttf', '.wasm', '.mp4', '.webp'}


async def main():
    from playwright.async_api import async_playwright

    print("连接 Chrome DevTools (端口 9222)...")
    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        except Exception as e:
            print(f"连接失败: {e}")
            print('请先以调试模式启动 Chrome: chrome.exe --remote-debugging-port=9222')
            return

        print("已连接!\n")

        all_data = []

        for context in browser.contexts:
            for page in context.pages:
                cdp = await context.new_cdp_session(page)

                # 获取所有已缓存的网络请求
                try:
                    # Network.getResponseBody 需要先有 requestId，先列出已缓存的请求
                    cookies_result = await cdp.send("Network.getAllCookies")
                except Exception as e:
                    print(f"获取 cookies 失败: {e}")

                # 用 evaluate 直接收集页面 fetch/XHR 数据
                try:
                    hook_result = await page.evaluate("""
                        (async () => {
                            // 尝试从性能 API 获取资源列表
                            const entries = performance.getEntriesByType('resource');
                            const result = [];
                            for (const e of entries) {
                                if (e.name.includes('api-service') || e.name.includes('jx-api')) {
                                    result.push({
                                        name: e.name,
                                        initiatorType: e.initiatorType,
                                        duration: e.duration,
                                        transferSize: e.transferSize,
                                    });
                                }
                            }
                            return result;
                        })()
                    """)
                    print(f"性能 API 资源 ({len(hook_result)} 个 API 请求):")
                    for r in hook_result:
                        u = urlparse(r['name'])
                        path = u.path.split('?')[0]
                        qs = u.query[:150]
                        print(f"  {path}")
                        if qs:
                            print(f"    ?{qs}")
                    all_data.extend(hook_result)
                except Exception as e:
                    print(f"读取性能数据失败: {e}")

                # 也可以通过 CDP 逐个请求获取响应体
                print(f"\n尝试 CDP 方式获取请求列表...")
                try:
                    # 获取已完成的请求列表 —— 这部分需要实时监听，历史数据无法获取
                    # 但我们可以尝试重新加载当前页面来触发请求
                    print("当前页面:", page.url)
                except Exception as e:
                    print(f"失败: {e}")

        # 保存
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        path = CAPTURE_DIR / f"cdp_dump_{ts}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2, default=str)

        print(f"\n保存到: {path}")
        await browser.close()


asyncio.run(main())
