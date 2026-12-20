"""直接对比两个方案的效率和数据质量"""
from local_settings import client_identifiers, session_cookies
import io, sys, json, asyncio, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

cookies = session_cookies()

cookies_list = [{'name':k,'value':v,'domain':'.chanmama.com','path':'/'} for k,v in cookies.items()]
headers = {'User-Agent':'Mozilla/5.0','Accept':'application/json','Origin':'https://www.chanmama.com',
           **client_identifiers(),
           'x-client-version':'1','x-encrypt-version':'2','x-platform-id':'10000'}


async def test_browser():
    """方案B: Playwright 浏览器 — 从页面 DOM 或拦截的 API 响应提取商品数据"""
    from playwright.async_api import async_playwright

    t0 = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context()
        await ctx.add_cookies(cookies_list)
        page = await ctx.new_page()

        # 拦截所有 API 响应（在它们被加密之前？不，页面接收到的就是加密的）
        # 但页面会解密并渲染 — 我们从 DOM 提取
        # 更好的方法是用 route 拦截加密响应，然后让页面继续处理，同时我们用 CDP 获取
        captured = []

        async def on_response(response):
            url = response.url
            if 'v6/product/search' in url:
                try:
                    body = await response.text()
                    captured.append({'url': url, 'body': body[:500]})
                except:
                    pass

        page.on('response', on_response)

        await page.goto('https://www.chanmama.com/productRank?keyword=%E9%9D%A2%E8%86%9C', timeout=30000)
        await asyncio.sleep(8)  # 等数据加载

        # 方案B-1: DOM 提取
        dom_items = await page.evaluate("""
            () => {
                const results = [];
                const rows = document.querySelectorAll('tr, .el-table__row, [class*="row"], li');
                for (const row of rows) {
                    const cells = row.querySelectorAll('td, th, .cell, [class*="cell"], span');
                    const texts = Array.from(cells).map(c => c.textContent?.trim()).filter(t => t && t.length > 1);
                    if (texts.length >= 4) results.push(texts);
                }
                return results.slice(0, 5);
            }
        """)

        # 方案B-2: 页面是否有全局状态存储数据
        state_data = await page.evaluate("""
            () => {
                // 尝试从 Vue/Pinia store 获取数据
                const app = document.querySelector('#app');
                if (app && app.__vue_app__) {
                    const vm = app.__vue_app__;
                    return {hasVue: true, hasStore: !!vm.config?.globalProperties?.$store};
                }
                return {hasVue: false};
            }
        """)

        elapsed = time.time() - t0
        await browser.close()

        return {
            'dom_items': len(dom_items),
            'dom_sample': dom_items[:2],
            'api_captured': len(captured),
            'api_sample': [c['body'][:200] for c in captured[:2]],
            'state': state_data,
            'time': f'{elapsed:.1f}s',
        }


def test_http():
    """方案A: 纯HTTP — 通过已有 API 获取商品相关数据"""
    import requests
    t0 = time.time()

    results = {}

    # 达人搜索 → 达人带货的商品数据
    r = requests.get('https://api-service.chanmama.com/v5/home/author/search',
        params={'keyword':'美妆','page':'1','size':'5', 'sort_field':'total_gmv_30', 'sort_order':'desc'},
        headers=headers, cookies=cookies, timeout=15)
    data = r.json()
    authors = data['data']['list']
    results['daren_search'] = {
        'items': len(authors),
        'sample_fields': list(authors[0].keys())[:20],
        'product_fields': [k for k in authors[0].keys() if 'product' in k or 'amount' in k or 'volume' in k or 'gmv' in k],
    }

    # 达人列表中有带货商品信息
    author_with_products = [a for a in authors[:3] if a.get('bring_live_products')]
    results['authors_with_products'] = len(author_with_products)

    # 短视频→带货商品
    r2 = requests.get('https://api-service.chanmama.com/v1/home/aweme/search',
        params={'keyword':'美妆','page':'1','size':'5'},
        headers=headers, cookies=cookies, timeout=15)
    data2 = r2.json()
    awemes = data2['data']['list']
    results['aweme_search'] = {
        'items': len(awemes),
        'sample_fields': list(awemes[0].keys())[:20],
        'product_fields': [k for k in awemes[0].keys() if 'product' in k or 'goods' in k or 'item' in k],
    }

    # 商品分类树
    r3 = requests.get('https://api-service.chanmama.com/v1/product/categoryV7', headers=headers, cookies=cookies, timeout=15)
    data3 = r3.json()
    inner3 = data3.get('data', {})
    cats = inner3.get('list', inner3) if isinstance(inner3, dict) else inner3
    results['categories'] = len(cats) if isinstance(cats, list) else 0

    elapsed = time.time() - t0
    results['time'] = f'{elapsed:.1f}s'
    return results


if __name__ == '__main__':
    print('=' * 60)
    print('方案A: 纯HTTP (无浏览器)')
    print('=' * 60)
    http_result = test_http()
    print(json.dumps(http_result, ensure_ascii=False, indent=2))

    print()
    print('=' * 60)
    print('方案B: Playwright 浏览器 DOM 提取')
    print('=' * 60)
    browser_result = asyncio.run(test_browser())
    print(json.dumps(browser_result, ensure_ascii=False, indent=2))
