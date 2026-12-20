"""
第四轮：在页面 JS 上下文中直接 hook fetch 和 XMLHttpRequest，
确保捕获到所有 HTTP 请求，无论域名和路径。
"""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)

INJECT_JS = r"""
// 在页面上下文中 hook fetch 和 XHR
window.__captured = [];

// Hook fetch
const origFetch = window.fetch;
window.fetch = async function(...args) {
    const start = Date.now();
    const reqInfo = {
        type: 'fetch_request',
        url: typeof args[0] === 'string' ? args[0] : (args[0]?.url || String(args[0])),
        method: (args[0]?.method || 'GET').toUpperCase(),
        headers: args[0]?.headers ? Object.fromEntries(new Headers(args[0].headers).entries()) : {},
        body: typeof args[1] === 'string' ? args[1].substring(0, 5000) : '',
        timestamp: start,
    };
    window.__captured.push(reqInfo);
    console.log('[HOOK_FETCH]', reqInfo.method, reqInfo.url.substring(0, 200));

    const resp = await origFetch.apply(this, args);
    const clone = resp.clone();
    try {
        const text = await clone.text();
        window.__captured.push({
            type: 'fetch_response',
            url: reqInfo.url,
            status: resp.status,
            headers: Object.fromEntries(resp.headers.entries()),
            body: text.substring(0, 8000),
            timestamp: Date.now(),
        });
    } catch(e) {}

    return resp;
};

// Hook XHR
const origXHROpen = XMLHttpRequest.prototype.open;
const origXHRSend = XMLHttpRequest.prototype.send;

XMLHttpRequest.prototype.open = function(method, url, ...rest) {
    this.__capture = { method: method.toUpperCase(), url: String(url), timestamp: Date.now() };
    this.addEventListener('load', function() {
        const resp = {
            type: 'xhr_response',
            url: this.__capture.url,
            status: this.status,
            body: this.responseText ? this.responseText.substring(0, 8000) : '',
            timestamp: Date.now(),
        };
        window.__captured.push(resp);
    });
    return origXHROpen.call(this, method, url, ...rest);
};

XMLHttpRequest.prototype.send = function(body) {
    if (this.__capture) {
        this.__capture.body = body ? String(body).substring(0, 5000) : '';
        this.__capture.type = 'xhr_request';
        window.__captured.push(this.__capture);
        console.log('[HOOK_XHR]', this.__capture.method, this.__capture.url.substring(0, 200));
    }
    return origXHRSend.call(this, body);
};

console.log('[HOOK] fetch and XHR hooks installed');
"""

def bj_now():
    return datetime.now(CST).strftime("%H:%M:%S")

def is_static(url: str) -> bool:
    skip = [".js", ".css", ".png", ".jpg", ".jpeg", ".svg", ".woff", ".ico", ".gif", ".ttf", ".wasm", ".mp4"]
    return any(url.endswith(ext) for ext in skip)

async def main():
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--no-sandbox"])
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        page = await context.new_page()

        # 注入 hook 脚本
        await context.add_init_script(INJECT_JS.replace('\r', ''))

        # 打开登录页
        page.on("console", lambda msg: print(f"[CONSOLE] {msg.text}") if "HOOK" in msg.text else None)

        print("=== 蝉妈妈 API 抓包 (第四轮 — JS Hook) ===")
        print("1. 登录账号")
        print("2. 进入 达人搜索 -> 搜索关键词 -> 等列表加载 -> 点击达人详情")
        print("3. 进入 商品搜索 -> 搜索 -> 等列表加载")
        print("4. 进入 店铺页面")
        print("5. 按 Ctrl+C 退出")
        print()

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)

        try:
            await asyncio.Event().wait()
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass

        # 从页面取出捕获数据
        try:
            captured = await page.evaluate("() => window.__captured")
            print(f"\n从页面取出 {len(captured)} 条记录")
        except Exception as e:
            print(f"\n读取数据失败: {e}")
            captured = []

        # 保存
        ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        save_path = CAPTURE_DIR / f"round4_hook_{ts}.json"
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(captured, f, ensure_ascii=False, indent=2, default=str)

        # 分析
        urls = set()
        for item in captured:
            if "url" in item and not is_static(item["url"]):
                urls.add(item["url"][:200])
        print(f"\n非静态 URL ({len(urls)} 个):")
        for u in sorted(urls):
            print(f"  {u}")

        print(f"\n保存到: {save_path}")
        await browser.close()

asyncio.run(main())
