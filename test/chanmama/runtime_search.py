"""
直接搜浏览器运行时的解密函数和密钥——不走 HAR，不走 JS 文件，直接从内存搜。
"""
import io, sys, json, asyncio
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"

SEARCH_JS = r"""
() => {
    const results = {};

    // 1. 搜索 window 下的密钥相关属性
    const keyLike = [];
    for (const k of Object.getOwnPropertyNames(window)) {
        const name = k.toLowerCase();
        if (name.includes('key') || name.includes('secret') || name.includes('token') ||
            name.includes('encrypt') || name.includes('decrypt') || name.includes('cipher') ||
            name.includes('iv') || name.includes('salt')) {
            try {
                const val = window[k];
                const type = typeof val;
                let desc = type;
                if (type === 'string') desc = val.substring(0, 200);
                else if (type === 'function') desc = val.toString().substring(0, 200);
                else if (type === 'object' && val !== null) desc = Object.keys(val).join(', ').substring(0, 200);
                keyLike.push({key: k, type, desc});
            } catch(e) { keyLike.push({key: k, error: e.message}); }
        }
    }
    results.windowKeys = keyLike;

    // 2. 搜索 localStorage / sessionStorage
    const storageItems = [];
    for (const store of [localStorage, sessionStorage]) {
        for (let i = 0; i < store.length; i++) {
            const k = store.key(i);
            const n = k.toLowerCase();
            if (n.includes('key') || n.includes('token') || n.includes('secret') ||
                n.includes('encrypt') || n.includes('auth') || n.includes('session')) {
                storageItems.push({source: store === localStorage ? 'localStorage' : 'sessionStorage', key: k, value: store.getItem(k).substring(0, 200)});
            }
        }
    }
    results.storage = storageItems;

    // 3. 尝试找 window.__NUXT__ 或 __NEXT_DATA__ 等 SSR 数据
    for (const k of ['__NUXT__', '__NEXT_DATA__', '__INITIAL_STATE__', '__APP_DATA__', '__STORE__']) {
        if (window[k]) {
            results[k] = typeof window[k] === 'string' ? window[k].substring(0, 500) : JSON.stringify(window[k]).substring(0, 500);
        }
    }

    // 4. 搜索全局的所有字符串属性（找 base64 密钥）
    const base64Like = [];
    function searchObj(obj, path, depth) {
        if (depth > 3 || !obj || typeof obj !== 'object') return;
        if (path.length > 60) return; // 防止过深
        try {
            for (const k of Object.getOwnPropertyNames(obj)) {
                if (k === 'prototype' || k === '__proto__' || k === 'constructor') continue;
                try {
                    const v = obj[k];
                    if (typeof v === 'string' && v.length >= 24 && v.length <= 44 && /^[A-Za-z0-9+/=]+$/.test(v)) {
                        // 检查上下文是否加密相关
                        const fullPath = path + '.' + k;
                        if (fullPath.toLowerCase().match(/key|secret|iv|encrypt|decrypt|cipher|aes|token/)) {
                            base64Like.push({path: fullPath, value: v});
                        }
                    }
                } catch(e) {}
            }
        } catch(e) {}
    }
    searchObj(window, 'window', 0);
    results.base64Strings = base64Like.slice(0, 20);

    // 5. 检查 __webpack_require__ 模块缓存
    if (window.__webpack_require__ || window.webpackJsonp || window.__webpack_modules__) {
        results.hasWebpack = true;
        // 尝试获取 webpack 模块列表
        if (window.__webpack_require__ && window.__webpack_require__.c) {
            const moduleIds = Object.keys(window.__webpack_require__.c);
            results.webpackModuleCount = moduleIds.length;
            // 搜索包含 encrypt/decrypt 的模块
            const cryptoModules = [];
            for (const id of moduleIds.slice(0, 500)) {
                try {
                    const m = window.__webpack_require__.c[id];
                    if (m && m.exports) {
                        const src = typeof m.exports === 'function' ? m.exports.toString() : JSON.stringify(m.exports);
                        if (src.match(/encrypt|decrypt|AES|Cipher|decipher/i)) {
                            cryptoModules.push({id, snippet: src.substring(0, 300)});
                        }
                    }
                } catch(e) {}
            }
            results.cryptoModules = cryptoModules;
        }
    } else {
        results.hasWebpack = false;
    }

    // 6. 找 Vue/React 应用实例
    const vueApp = document.querySelector('#app')?.__vue_app__ || document.querySelector('[data-v-]') || document.body.__vue_app__;
    if (vueApp) {
        results.framework = 'Vue 3';
        // 尝试访问 pinia store / vuex
        if (vueApp.config?.globalProperties) {
            results.globalProps = Object.keys(vueApp.config.globalProperties).join(', ');
        }
    }
    const reactRoot = document.getElementById('__next') || document.getElementById('root') || document.getElementById('app');
    if (reactRoot && reactRoot._reactRootContainer) {
        results.framework = 'React';
    }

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

        # 执行搜索
        print("\n正在搜索浏览器内存中的加密密钥...")
        result_str = await page.evaluate(SEARCH_JS)
        results = json.loads(result_str)

        # 保存完整输出
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        output_path = CAPTURE_DIR / f"runtime_search_{ts}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result_str)

        # 摘要
        print(f"\n=== 搜索摘要 ===")
        print(f"Window 密钥相关属性: {len(results.get('windowKeys',[]))} 个")
        for item in results.get('windowKeys', [])[:15]:
            print(f"  window.{item['key']}: {item['type']} = {item.get('desc','')[:100]}")

        print(f"\nStorage 密钥相关项: {len(results.get('storage',[]))} 个")
        for item in results.get('storage', []):
            print(f"  {item['source']}.{item['key']}: {item['value'][:100]}")

        print(f"\nBase64 密钥字符串: {len(results.get('base64Strings',[]))} 个")
        for item in results.get('base64Strings', []):
            print(f"  {item['path']}: {item['value']}")

        if results.get('hasWebpack'):
            print(f"\nWebpack 模块数: {results.get('webpackModuleCount',0)}")
            print(f"加密相关模块: {len(results.get('cryptoModules',[]))} 个")
            for m in results.get('cryptoModules', []):
                print(f"  module[{m['id']}]: {m['snippet'][:200]}")

        print(f"\n完整输出: {output_path}")
        print(f"框架: {results.get('framework', '未知')}")

        await browser.close()


asyncio.run(main())
