"""从页面 JS 源码中提取 API 端点"""
from local_settings import browser_cookies
import io, sys, json, re, asyncio
from urllib.parse import urlparse, urljoin
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

async def main():
    from playwright.async_api import async_playwright

    cookies_list = browser_cookies()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context()
        await ctx.add_cookies(cookies_list)
        page = await ctx.new_page()

        # 拦截所有请求和响应来记录 API 调用
        all_requests = []
        page.on("request", lambda req: all_requests.append({
            "url": req.url, "method": req.method,
            "resource_type": req.resource_type,
        }) if "api-service" in req.url or "jx-api" in req.url else None)

        # 访问店铺排行
        print("访问 shopRank...")
        await page.goto("https://www.chanmama.com/shopRank", timeout=30000, wait_until="networkidle")
        await asyncio.sleep(3)

        # 尝试点击页面上的元素来触发数据加载
        print("尝试触发数据加载...")
        clicks = await page.evaluate("""() => {
            const clickable = [];
            // 找所有可能的点击目标
            const selectors = ['.tab-item', '.cmm-tabs-item', '.rank-tab', '[class*="tab"]',
                              '.filter-item', '.cmm-select', '.cmm-dropdown',
                              'button', '.ant-tabs-tab', '.el-tabs__item'];
            for (const sel of selectors) {
                const els = document.querySelectorAll(sel);
                for (const el of els) {
                    clickable.push({sel, text: el.textContent.trim().slice(0, 30), visible: el.offsetParent !== null});
                }
            }
            return clickable.slice(0, 20);
        }""")
        for c in clicks:
            if c['visible']:
                print(f"  {c['sel']}: {c['text']}")

        # 尝试点击一些元素
        try:
            # 尝试点击 tab 元素
            tabs = await page.query_selector_all('[class*="tab"]')
            for tab in tabs[:5]:
                try:
                    text = await tab.text_content()
                    if text and text.strip():
                        print(f"  点击: {text.strip()[:30]}")
                        await tab.click()
                        await asyncio.sleep(2)
                except:
                    pass
        except:
            pass

        await asyncio.sleep(3)

        # 输出所有 API 请求
        seen = set()
        print(f"\n捕获的 API 请求 ({len(all_requests)}):")
        for r in all_requests:
            path = urlparse(r['url']).path
            if path not in seen:
                seen.add(path)
                print(f"  {r['method']:6s} [{r['resource_type']}] {path}")

        await browser.close()

asyncio.run(main())
