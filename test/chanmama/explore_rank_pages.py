"""通过页面 JS 运行时探索排行页的数据来源 — 从 Vue app state 提取 API 路径和数据"""
from local_settings import browser_cookies
import io, sys, json, asyncio
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"


async def explore_page(page, name, url):
    """访问页面，从运行时提取信息"""
    print(f"\n{'='*60}")
    print(f"探索: {name}")
    print(f"URL: {url}")
    print(f"{'='*60}")

    await page.goto(url, timeout=30000, wait_until="networkidle")
    await asyncio.sleep(5)

    # 提取 Vue app / Nuxt 数据
    results = await page.evaluate("""() => {
        const info = {};

        // 1. Nuxt state
        if (window.__NUXT__) {
            info.nuxtKeys = Object.keys(window.__NUXT__).slice(0, 30);
            const state = window.__NUXT__.state || window.__NUXT__;
            info.nuxtStateKeys = Object.keys(state).slice(0, 30);
        }

        // 2. Vue instances
        const vueRoot = document.querySelector('#__nuxt, #app, [data-v-]');
        if (vueRoot && vueRoot.__vue_app__) {
            info.hasVueApp = true;
        }

        // 3. Pinia / Vuex stores
        if (window.$nuxt && window.$nuxt.$store) {
            try {
                info.storeState = Object.keys(window.$nuxt.$store.state || {});
            } catch(e) {}
        }

        // 4. Any global data stores
        for (let key of Object.keys(window)) {
            if (key.startsWith('__') || key.includes('store') || key.includes('state') || key.includes('data')) {
                try {
                    const val = window[key];
                    if (val && typeof val === 'object' && !Array.isArray(val)) {
                        const keys = Object.keys(val).slice(0, 20);
                        if (keys.length > 0 && keys.length < 100) {
                            info['global_' + key] = keys;
                        }
                    }
                } catch(e) {}
            }
        }

        // 5. 查找所有已加载的 API endpoint — 从性能 API
        const apiCalls = [];
        try {
            const entries = performance.getEntriesByType('resource');
            for (const e of entries) {
                if (e.name.includes('api-service') || e.name.includes('jx-api')) {
                    apiCalls.push(e.name);
                }
            }
        } catch(e) {}
        info.apiCalls = apiCalls.slice(0, 50);

        return JSON.stringify(info);
    }""")

    info = json.loads(results)
    print(f"  Nuxt keys: {info.get('nuxtKeys', 'N/A')}")
    print(f"  Vue app: {info.get('hasVueApp', False)}")
    print(f"  Store state: {info.get('storeState', 'N/A')}")

    api_calls = info.get('apiCalls', [])
    print(f"  API calls ({len(api_calls)}):")
    for api in api_calls:
        # 只显示 path 部分
        from urllib.parse import urlparse
        p = urlparse(api)
        print(f"    {p.path}{'?'+p.query[:80] if p.query else ''}")

    return info


async def main():
    from playwright.async_api import async_playwright

    cookies_list = browser_cookies()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context()
        await ctx.add_cookies(cookies_list)
        page = await ctx.new_page()

        pages_to_explore = [
            ("店铺排行", "https://www.chanmama.com/shopRank"),
            ("直播排行", "https://www.chanmama.com/liveRank"),
            ("商品排行", "https://www.chanmama.com/productRank"),
        ]

        all_infos = {}
        for name, url in pages_to_explore:
            info = await explore_page(page, name, url)
            all_infos[name] = info

        await browser.close()

        # 汇总
        print(f"\n{'='*60}")
        print("汇总: 所有 API 端点")
        all_apis = set()
        for name, info in all_infos.items():
            for api in info.get('apiCalls', []):
                from urllib.parse import urlparse
                all_apis.add(urlparse(api).path)
        for api in sorted(all_apis):
            print(f"  {api}")


asyncio.run(main())
