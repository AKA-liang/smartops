"""
第六轮：极简方案。不做任何异步 body 读取，只记录 request URL + headers。
把 hook JS 产出的数据通过 console.log 直接输出，Python 只做转发写入。
"""

import asyncio
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)
OUT = CAPTURE_DIR / f"round6_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.jsonl"

HOOK = """
// 注入 fetch/XHR hook，数据通过 fetch 发到本地
(function() {
    const LOCAL = 'http://127.0.0.1:18765';
    let count = 0;

    function push(data) {
        // 用 fetch 发到本地收集服务器（忽略失败）
        fetch(LOCAL + '/push', {
            method: 'POST',
            mode: 'no-cors',
            body: JSON.stringify(data),
            headers: {'Content-Type': 'text/plain'}
        }).catch(() => {});
    }

    // Hook fetch
    const _fetch = window.fetch;
    window.fetch = async function(...args) {
        const url = typeof args[0] === 'string' ? args[0] : (args[0]?.url || '');
        const method = (args[0]?.method || 'GET').toUpperCase();
        push({type: 'req', url: url, method: method, ts: Date.now()});

        const resp = await _fetch.apply(this, args);
        try {
            const clone = resp.clone();
            const text = await clone.text();
            push({type: 'res', url: url, status: resp.status, body: text.substring(0, 5000), ts: Date.now()});
        } catch(e) {}
        return resp;
    };

    // Hook XHR
    const _open = XMLHttpRequest.prototype.open;
    const _send = XMLHttpRequest.prototype.send;
    XMLHttpRequest.prototype.open = function(method, url) {
        this.__u = String(url); this.__m = method.toUpperCase();
        return _open.apply(this, arguments);
    };
    XMLHttpRequest.prototype.send = function(body) {
        const u = this.__u, m = this.__m;
        if (u) push({type: 'req', url: u, method: m, ts: Date.now()});
        this.addEventListener('load', function() {
            push({type: 'res', url: u, status: this.status, body: (this.responseText||'').substring(0, 5000), ts: Date.now()});
        });
        return _send.apply(this, arguments);
    };
})();
"""


async def main():
    from aiohttp import web
    from playwright.async_api import async_playwright

    records = []

    async def handle_push(request):
        try:
            data = await request.text()
            records.append(json.loads(data))
            # 简要打印
            d = json.loads(data)
            url = d.get('url', '')[:150]
            if d['type'] == 'req':
                print(f"▶ {d.get('method','')} {url}")
            else:
                print(f"  [{d.get('status','?')}] {url}")
        except Exception:
            pass
        return web.Response(text='ok')

    # 启动本地收集服务器
    app = web.Application()
    app.router.add_post('/push', handle_push)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 18765)
    await site.start()
    print("本地收集服务器: http://127.0.0.1:18765")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        await context.add_init_script(HOOK)
        page = await context.new_page()

        print("=" * 60)
        print("蝉妈妈抓包 V6 — 实时收集模式")
        print("=" * 60)
        print("1. 登录 → 达人搜索 → 达人详情 → 商品搜索 → 店铺")
        print("2. 每个页面等待数据加载")
        print("3. 完成后关闭浏览器窗口")
        print()

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)

        try:
            await asyncio.Event().wait()
        except:
            pass

        await browser.close()

        # 写入文件
        with open(OUT, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        # 统计
        urls = set()
        for r in records:
            u = r.get("url", "")
            if u and not any(u.endswith(x) for x in [".js", ".css", ".png", ".jpg", ".svg", ".woff", ".ico", ".ttf", ".mp4"]):
                urls.add(u)
        print(f"\n捕获 {len(records)} 条, 非静态 URL {len(urls)} 个")
        print(f"保存到: {OUT}")

        await runner.cleanup()

asyncio.run(main())
