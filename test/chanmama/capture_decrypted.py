"""
更聪明的拦截方式：
1. 用 page.route() 拦截所有 API 请求
2. 在页面 JS 注入 JSON.parse 包装器来捕获解密后的数据
3. 用 CDP Network 获取原始响应

关键思路：页面解密数据后一定会调用 JSON.parse。
我们在 JSON.parse 外面包一层来捕获解密后的数据。
"""
import io, sys, json, asyncio, base64
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"

# 更健壮的拦截器——包装 JSON.parse 和 Response
HOOK_JS = """
() => {
    if (window.__cmHooked) return;
    window.__cmHooked = true;
    window.__cmData = [];

    const origParse = JSON.parse;
    JSON.parse = function(text, ...args) {
        const result = origParse.call(this, text, ...args);
        // 检查是否是业务 API 数据
        if (result && typeof result === 'object' && result.data !== undefined && result.errCode !== undefined) {
            // 检查是否是加密数据被解密后的结果
            const d = result.data;
            if (d && typeof d === 'object' && d.list !== undefined && !d.is_encrypt) {
                const entry = {
                    time: new Date().toISOString(),
                    keys: Object.keys(result),
                    dataKeys: Object.keys(d),
                    listLen: d.list?.length || 0,
                    sample: JSON.stringify(d.list?.[0] || d).substring(0, 300)
                };
                window.__cmData.push(entry);
                console.log('[HOOK] Decrypted data captured:', entry.keys, 'list:', entry.listLen);
            }
        }
        return result;
    };

    // 也包装 fetch 返回的 Response.json()
    const origFetch = window.fetch;
    window.fetch = function(...args) {
        return origFetch.apply(this, args).then(resp => {
            const origJson = resp.json;
            resp.json = function() {
                return origJson.call(this).then(data => {
                    // 已经被 JSON.parse 处理过，这里只是额外记录
                    return data;
                });
            };
            return resp;
        });
    };

    console.log('[HOOK] JSON.parse wrapper installed');
}
"""


async def main():
    from playwright.async_api import async_playwright

    ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
    output_path = CAPTURE_DIR / f"hook_{ts}.json"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--start-maximized"])
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        # 先导航到登录页
        await page.goto("https://www.chanmama.com/login")
        print("=" * 60)
        print("请登录蝉妈妈，然后浏览达人搜索/商品搜索页面")
        print("操作完成后按 Enter")
        print("=" * 60)

        # 注入钩子
        await page.evaluate(HOOK_JS)
        print("钩子已注入\n")

        await asyncio.get_event_loop().run_in_executor(None, input, "操作完成后按 Enter...")

        # 读取捕获结果
        try:
            results = await page.evaluate("window.__cmData || []")
            print(f"\n捕获 {len(results)} 条解密数据")

            if results:
                for r in results:
                    print(f"\n  {r['time']}")
                    print(f"  keys: {r['keys']}  dataKeys: {r['dataKeys']}  listLen: {r['listLen']}")
                    print(f"  sample: {r['sample'][:200]}")

                with open(output_path, "w", encoding="utf-8") as f:
                    json.dump(results, f, ensure_ascii=False, indent=2)
                print(f"\n保存到: {output_path}")
            else:
                print("未捕获到数据，可能需要在导航后重新注入钩子")
                # 尝试现在注入
                await page.evaluate(HOOK_JS)
                print("已重新注入。请在页面上刷新或操作一下，再按 Enter...")
                await asyncio.get_event_loop().run_in_executor(None, input)

                results = await page.evaluate("window.__cmData || []")
                print(f"第二次捕获: {len(results)} 条")

        except Exception as e:
            print(f"读取失败: {e}")

        await browser.close()


asyncio.run(main())
