"""
第二轮搜索：深入 Webpack 模块缓存和关键 JS chunk，定位 AES 解密逻辑。
"""
import io, sys, json, asyncio
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"

DEEP_SEARCH_JS = r"""
() => {
    const results = {};

    // === 1. 搜索 Webpack chunks ===
    // 新版本的蝉妈妈可能不用 webpack，先检测模块系统
    results.moduleSystem = 'unknown';
    const checks = {
        webpackJsonp: typeof window.webpackJsonp,
        __webpack_require__: typeof window.__webpack_require__,
        __webpack_modules__: typeof window.__webpack_modules__,
        __APP_DATA__: typeof window.__APP_DATA__,
        __NEXT_DATA__: typeof window.__NEXT_DATA__,
        __NUXT__: typeof window.__NUXT__,
        __umi__: typeof window.__umi__,
    };
    results.checks = checks;

    // === 2. 搜所有 script 标签的 src，找到主要的 app chunk ===
    const scripts = [];
    for (const s of document.querySelectorAll('script[src]')) {
        scripts.push(s.src);
    }
    results.scriptCount = scripts.length;
    // 只保留业务 JS（过滤掉 CDN/chunk）
    const bizScripts = scripts.filter(s => s.includes('chanmama') || s.includes('static'));
    results.bizScripts = bizScripts.slice(0, 30);

    // === 3. 从所有内联 script 搜加密相关代码 ===
    const inlineScripts = [];
    for (const s of document.querySelectorAll('script:not([src])')) {
        const text = s.textContent || '';
        if (text.length > 50) {
            inlineScripts.push({len: text.length, text: text.substring(0, 200)});
        }
    }
    results.inlineScripts = inlineScripts;

    // === 4. 关键：搜索 fetch 的响应拦截器 ===
    // 在原型链上找可能被包装过的函数
    results.origFetchModified = window.fetch.toString().includes('[native code]') ? 'native' : 'WRAPPED';

    // === 5. 搜索全局作用域里的字符串（通过遍历 Object.keys） ===
    // 找含 encrypt/decrypt/AES 的字符串属性值
    const stringProps = [];
    function deepSearchString(obj, path, depth) {
        if (depth > 2) return;
        if (!obj || typeof obj !== 'object') return;
        if (obj === window && depth > 1) return; // 第一层已搜过
        try {
            const keys = Object.getOwnPropertyNames(obj).slice(0, 50);
            for (const k of keys) {
                if (k === 'prototype' || k === '__proto__') continue;
                try {
                    const v = obj[k];
                    if (typeof v === 'string' && v.length >= 10) {
                        const lower = v.toLowerCase();
                        if (lower.includes('encrypt') || lower.includes('decrypt') ||
                            lower.includes('cipher') || lower.includes('aes-') ||
                            lower.includes('mode:cbc') || lower.includes('pkcs7')) {
                            stringProps.push({path: path + '.' + k, value: v.substring(0, 200)});
                        }
                    }
                } catch(e) {}
            }
        } catch(e) {}
    }

    // 搜索可能的全局 app 对象
    const appCandidates = ['__app__', '__store__', '__pinia', '__vuex', 'store', 'app', '__APP__'];
    for (const name of appCandidates) {
        if (window[name]) {
            deepSearchString(window[name], 'window.' + name, 0);
        }
    }
    results.encryptStrings = stringProps;

    // === 6. 搜索 Function.prototype.toString 来查是否有加密相关的闭包 ===
    // 检查所有 <script> 标签的 src 内容（通过 fetch）
    // 这里只能通过检查已加载的模块来间接获取

    // === 7. 最关键：检查是否有全局的加密函数 ===
    // 有些应用会把 decrypt 函数挂在 window 上
    const globalFuncs = [];
    for (const k of Object.getOwnPropertyNames(window)) {
        if (k.length < 3) continue;
        const lower = k.toLowerCase();
        if (lower.includes('decrypt') || lower.includes('encrypt') ||
            lower.includes('crypto') || lower.includes('cipher') ||
            lower.includes('aes') || lower.includes('base64')) {
            const val = window[k];
            if (typeof val === 'function') {
                globalFuncs.push({name: k, code: val.toString().substring(0, 500)});
            } else if (typeof val === 'object' && val !== null) {
                globalFuncs.push({name: k, keys: Object.keys(val).join(', ')});
            } else if (typeof val === 'string') {
                globalFuncs.push({name: k, value: val.substring(0, 200)});
            }
        }
    }
    results.globalCryptoFuncs = globalFuncs;

    // === 8. 检查 Service Worker（可能拦截请求做解密） ===
    results.serviceWorker = !!navigator.serviceWorker?.controller;

    return JSON.stringify(results, null, 2);
}
"""


async def main():
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--start-maximized"])
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        await page.goto("https://www.chanmama.com/login")
        print("=" * 60)
        print("请登录蝉妈妈，浏览达人搜索 + 商品搜索页面")
        print("等商品搜索结果加载后，按 Enter")
        print("=" * 60)

        await asyncio.get_event_loop().run_in_executor(None, input)

        result_str = await page.evaluate(DEEP_SEARCH_JS)
        results = json.loads(result_str)

        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        output_path = CAPTURE_DIR / f"deep_search_{ts}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result_str)

        print(f"\n=== 搜索摘要 ===")
        print(f"模块系统: {results.get('moduleSystem')}")
        print(f"检测: {json.dumps(results.get('checks',{}), ensure_ascii=False)}")
        print(f"Script 标签: {results.get('scriptCount',0)} 个")
        print(f"业务 Scripts: {len(results.get('bizScripts',[]))} 个")
        for s in results.get('bizScripts', [])[:10]:
            print(f"  {s.split('/')[-1][:80]}")

        print(f"\nFetch 是否被修改: {results.get('origFetchModified')}")
        print(f"Service Worker: {results.get('serviceWorker')}")
        print(f"全局加密函数: {len(results.get('globalCryptoFuncs',[]))} 个")
        for f in results.get('globalCryptoFuncs', []):
            print(f"  {f['name']}: {f.get('code','')[:200]}{f.get('keys','')}{f.get('value','')}")

        print(f"\n加密字符串: {len(results.get('encryptStrings',[]))} 个")
        for s in results.get('encryptStrings', []):
            print(f"  {s['path']}: {s['value']}")

        print(f"\n完整输出: {output_path}")

        await browser.close()


asyncio.run(main())
