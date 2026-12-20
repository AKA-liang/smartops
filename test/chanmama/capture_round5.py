"""
第五轮：实时保存模式。
在页面中 hook fetch/XHR，每捕获到新数据就通过 console.log 带标记输出，
Python 端监听 console 事件实时写入文件，不怕浏览器中途关闭。
"""

import asyncio
import json
import os
import sys
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"
CAPTURE_DIR.mkdir(exist_ok=True)

OUTPUT_FILE = CAPTURE_DIR / f"round5_{datetime.now(CST).strftime('%Y%m%d_%H%M%S')}.jsonl"

INJECT_JS = r"""
(function() {
    window.__saved_n = 0;

    function record(obj) {
        // 通过 console.log 带特殊前缀输出，Python 端监听收集
        console.log('__CAPTURE__' + JSON.stringify(obj));
    }

    // Hook fetch
    const origFetch = window.fetch;
    window.fetch = async function(...args) {
        const url = typeof args[0] === 'string' ? args[0] : (args[0]?.url || String(args[0]));
        const headers = {};
        try {
            if (args[0]?.headers) {
                new Headers(args[0].headers).forEach((v, k) => headers[k] = v);
            }
        } catch(e) {}

        record({
            type: 'fetch_request',
            url: url,
            method: (args[0]?.method || 'GET').toUpperCase(),
            headers: headers,
            body: (typeof args[1] === 'string' ? args[1] : '').substring(0, 5000),
            ts: Date.now()
        });

        const resp = await origFetch.apply(this, args);
        try {
            const clone = resp.clone();
            const text = await clone.text();
            record({
                type: 'fetch_response',
                url: url,
                status: resp.status,
                body: text.substring(0, 8000),
                ts: Date.now()
            });
        } catch(e) {}

        return resp;
    };

    // Hook XHR
    const origOpen = XMLHttpRequest.prototype.open;
    const origSend = XMLHttpRequest.prototype.send;

    XMLHttpRequest.prototype.open = function(method, url) {
        this.__meta = { method: method.toUpperCase(), url: String(url) };
        origOpen.apply(this, arguments);
    };

    XMLHttpRequest.prototype.send = function(body) {
        const meta = this.__meta;
        if (meta) {
            record({
                type: 'xhr_request',
                url: meta.url,
                method: meta.method,
                body: body ? String(body).substring(0, 5000) : '',
                ts: Date.now()
            });
        }
        this.addEventListener('load', function() {
            record({
                type: 'xhr_response',
                url: meta.url,
                status: this.status,
                body: this.responseText ? this.responseText.substring(0, 8000) : '',
                ts: Date.now()
            });
        });
        origSend.apply(this, arguments);
    };

    console.log('[HOOK_READY] fetch/XHR hooks installed');
})();
"""


def is_static_url(url):
    skip = ('.js', '.css', '.png', '.jpg', '.jpeg', '.svg', '.woff', '.ico', '.gif', '.ttf', '.wasm', '.mp4')
    return url.endswith(skip)


def main():
    records = []

    def on_console(msg):
        text = msg.text
        if text.startswith("__CAPURE__"):
            try:
                data = json.loads(text[11:])
                records.append(data)
                url = data.get("url", "")[:150]
                t = data.get("type", "")[:10]
                if not is_static_url(data.get("url", "")):
                    # 实时写入 JSONL
                    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
                        f.write(json.dumps(data, ensure_ascii=False) + "\n")
                    status = data.get("status", "")

                    # 简要输出
                    tag = f"[{t}]"
                    if t.endswith("_request"):
                        print(f"▶ {tag} {data.get('method','')} {url}")
                    else:
                        try:
                            body = json.loads(data.get("body", "{}") or "{}")
                            if body.get("data", {}).get("is_encrypt"):
                                print(f"🔒 {tag} {status} {url}")
                            else:
                                codes = body.get("errCode") or body.get("code") or ""
                                keys = []
                                if isinstance(body.get("data"), dict):
                                    keys = list(body["data"].keys())[:5]
                                print(f"✓ {tag} {codes if codes else status} {url}  keys={keys}")
                        except:
                            print(f"◌ {tag} {status} {url}")
            except Exception as e:
                pass
        elif text.startswith("[HOOK_READY]"):
            print("✅ JS Hook 已就绪")

    print("=" * 60)
    print("蝉妈妈 API 抓包 (第五轮 — 实时保存)")
    print("=" * 60)
    print(f"输出文件: {OUTPUT_FILE}")
    print()
    print("1. 登录 → 达人搜索(等列表) → 达人详情 → 商品搜索 → 店铺")
    print("2. 每个页面等数据加载完再切走")
    print("3. 完成所有操作后，关闭浏览器窗口即可（或按 Ctrl+C）")
    print("4. 数据已实时保存到文件，不用担心丢失")
    print()

    import subprocess

    # 这次直接用 subprocess 运行 playwright，避免异步关闭问题
    script = r"""
import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(r'{capture_dir}')
INJECT_JS = '''{inject_js}'''

async def main():
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
        )
        context = await browser.new_context(
            viewport={{"width": 1920, "height": 1080}},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        await context.add_init_script(INJECT_JS)
        page = await context.new_page()

        # 把 console 消息转发到 stdout
        def on_console(msg):
            print(msg.text, flush=True)

        page.on("console", on_console)

        await page.goto("https://www.chanmama.com/login", wait_until="domcontentloaded", timeout=30000)

        try:
            await asyncio.Event().wait()
        except:
            pass

        await browser.close()

asyncio.run(main())
""".format(capture_dir=str(CAPTURE_DIR).replace('\\', '\\\\'), inject_js=INJECT_JS.replace("'", "\\'"))

    # 写入临时脚本
    tmp_script = CAPTURE_DIR / "_tmp_runner.py"
    with open(tmp_script, "w", encoding="utf-8") as f:
        f.write(script)

    proc = subprocess.Popen(
        [sys.executable, str(tmp_script)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        encoding="utf-8",
    )

    try:
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("__CAPTURE__"):
                on_console(type("ConsoleMsg", (), {"text": line})())
            elif "[HOOK_READY]" in line:
                print("✅ JS Hook 已就绪")
            elif "HOOK" in line or line:
                # 其他 console 输出
                if any(kw in line for kw in ["api", "chanmama", "search", "daren", "author"]):
                    print(f"[PAGE] {line[:200]}")
    except KeyboardInterrupt:
        pass
    finally:
        proc.terminate()
        proc.wait()

    # 最终统计
    print(f"\n===== 抓包完成 =====")
    print(f"数据已保存到: {OUTPUT_FILE}")

    # 去重统计
    urls = set()
    for r in records:
        url = r.get("url", "")
        if url and not is_static_url(url):
            urls.add(url[:200])

    print(f"\n捕获 {len(records)} 条，唯一非静态 URL: {len(urls)}")
    if urls:
        print("\n唯一 URL 列表:")
        for u in sorted(urls):
            print(f"  {u}")


if __name__ == "__main__":
    main()
