"""
终极 AES 密钥定位方案：
1. CDP Network 层拦截所有请求响应（获取加密的原始数据）
2. 包装 JSON.parse 记录解密前后的数据
3. 从 HTTP 响应文本 → JSON.parse 输入 → 对比差异定位解密层
"""
import io, sys, json, asyncio, base64
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"

# 页面端钩子：拦截 XMLHttpRequest 和 fetch 的响应处理
MONITOR_JS = """
() => {
    if (window.__monitorInstalled) return;
    window.__monitorInstalled = true;
    window.__monitorLog = [];

    function recordDecrypted(url, rawFirstBytes, parsedKeys) {
        window.__monitorLog.push({
            time: new Date().toISOString(),
            url: url.substring(0, 150),
            rawStart: rawFirstBytes,
            parsedKeys: parsedKeys
        });
    }

    // 包装 XMLHttpRequest —— 在原型级别拦截
    const OrigXHR = window.XMLHttpRequest;
    const OrigOpen = OrigXHR.prototype.open;
    const OrigSend = OrigXHR.prototype.send;
    const OrigSetHeader = OrigXHR.prototype.setRequestHeader;

    OrigXHR.prototype.open = function(method, url, ...rest) {
        this.__cmUrl = url;
        this.__cmMethod = method;
        return OrigOpen.apply(this, [method, url, ...rest]);
    };

    OrigXHR.prototype.send = function(...args) {
        const xhr = this;
        const origOnReady = xhr.onreadystatechange;

        xhr.addEventListener('readystatechange', function() {
            if (xhr.readyState === 4) {
                const url = xhr.__cmUrl || xhr.responseURL || '';
                if (url.includes('api-service') || url.includes('jx-api')) {
                    const raw = xhr.responseText || '';
                    const firstBytes = raw.substring(0, 200);
                    // 标记这个响应已被我们记录
                    xhr.__cmRecorded = true;
                    xhr.__cmRaw = firstBytes;
                    console.log('[MONITOR XHR]', url.substring(url.indexOf('/v')), 'len:', raw.length);
                }
            }
        });

        return OrigSend.apply(this, args);
    };

    // 包装 JSON.parse —— 在所有层面拦截
    const OrigParse = JSON.parse;
    JSON.parse = function(text, reviver) {
        const result = OrigParse(text, reviver);

        // 检查是否是有解密嫌疑的调用
        if (text && typeof text === 'string' && text.length > 100) {
            // 试着判断输入是否是 base64 或加密文本
            const isBase64 = /^[A-Za-z0-9+/=]+$/.test(text.trim());
            const looksEncrypted = isBase64 || text.includes('is_encrypt');

            if (looksEncrypted && result && typeof result === 'object') {
                const resultKeys = Object.keys(result).slice(0, 10);
                // 如果结果是 {"data":{...}, "errCode":...} 这种格式
                if (resultKeys.includes('data') || resultKeys.includes('errCode')) {
                    console.log('[MONITOR JSON.parse] input first 80:', text.substring(0, 80));
                    console.log('[MONITOR JSON.parse] output keys:', resultKeys);
                    if (result.data && typeof result.data === 'object') {
                        console.log('[MONITOR JSON.parse] data keys:', Object.keys(result.data).slice(0, 10));
                        console.log('[MONITOR JSON.parse] is_encrypt:', result.data.is_encrypt);
                    }

                    window.__monitorLog.push({
                        time: new Date().toISOString(),
                        type: 'jsonParse',
                        inputStart: text.substring(0, 150),
                        inputLen: text.length,
                        outputKeys: resultKeys,
                        isEncrypt: result?.data?.is_encrypt,
                        dataKeys: result?.data && typeof result.data === 'object' ? Object.keys(result.data).slice(0, 10) : [],
                    });
                }
            }
        }

        return result;
    };

    console.log('[MONITOR] Installed — XHR + JSON.parse hooks');
}
"""


async def main():
    from playwright.async_api import async_playwright

    ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
    output_path = CAPTURE_DIR / f"monitor_{ts}.json"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--start-maximized"])
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        # 使用 CDP Network 域监听网络请求
        cdp = await context.new_cdp_session(page)

        network_logs = []

        # 拦截响应
        cdp.on("Network.responseReceived", lambda params: asyncio.ensure_future(
            handle_response(cdp, params, network_logs)
        ))

        await cdp.send("Network.enable")

        print("=" * 60)
        print("请登录蝉妈妈，浏览达人搜索 + 商品搜索页面")
        print("等商品搜索结果显示后，按 Enter")
        print("=" * 60)

        await page.goto("https://www.chanmama.com/login")
        await asyncio.get_event_loop().run_in_executor(None, input)

        # 注入页面监控
        await page.evaluate(MONITOR_JS)
        print("监控已注入。现在请在页面上触发更多 API 请求（翻页/切换条件）...")
        print("然后按 Enter 导出")
        await asyncio.get_event_loop().run_in_executor(None, input)

        # 收集页面监控数据
        monitor_logs = await page.evaluate("window.__monitorLog || []")
        print(f"\n页面监控: {len(monitor_logs)} 条")
        print(f"CDP 网络: {len(network_logs)} 条")

        for log in monitor_logs:
            print(f"\n  [{log.get('type','?')}] {log.get('time','')}")
            print(f"    input: {log.get('inputStart','')[:120]}")
            print(f"    outputKeys: {log.get('outputKeys',[])}")
            print(f"    isEncrypt: {log.get('isEncrypt')}")
            print(f"    dataKeys: {log.get('dataKeys',[])}")

        # 保存
        all_data = {
            "monitor_logs": monitor_logs,
            "network_logs": [{
                "url": n["url"],
                "status": n.get("status"),
                "rawStart": n.get("rawStart", ""),
                "rawLen": n.get("rawLen", 0),
                "contentType": n.get("contentType", ""),
            } for n in network_logs],
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)

        print(f"\n完整输出: {output_path}")
        await browser.close()


async def handle_response(cdp, params, logs):
    """CDP Network.responseReceived 回调"""
    try:
        resp = params.get("response", {})
        url = resp.get("url", "")
        if "api-service" not in url and "jx-api" not in url:
            return

        request_id = params.get("requestId")
        if not request_id:
            return

        # 获取响应体
        try:
            body_result = await cdp.send("Network.getResponseBody", {"requestId": request_id})
            body = body_result.get("body", "")
            logs.append({
                "url": url,
                "status": resp.get("status"),
                "rawStart": body[:200] if body else "",
                "rawLen": len(body) if body else 0,
                "contentType": resp.get("mimeType", ""),
            })
        except Exception:
            pass  # 响应体可能不可用
    except Exception:
        pass


asyncio.run(main())
