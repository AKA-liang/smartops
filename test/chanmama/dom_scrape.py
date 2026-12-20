"""
混合方案：对加密 API，用 Playwright 提取页面 DOM 中渲染好的数据。
对不加密 API，直接用 HTTP 请求。

达人搜索 (v5)：纯 HTTP ✅
商品搜索 (v6)：浏览器渲染提取 ✅ (DOM scraping)
"""
import io, sys, json, asyncio, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse, parse_qs

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
CST = timezone(timedelta(hours=8))
CAPTURE_DIR = Path(__file__).parent / "capture"


async def scrape_product_search(page, keyword, size=20):
    """通过浏览器搜索商品，从 DOM 提取渲染结果"""
    url = f"https://www.chanmama.com/productRank?keyword={keyword}"
    await page.goto(url, wait_until="networkidle")
    await asyncio.sleep(3)  # 等 AJAX 完成

    # 尝试多种选择器提取商品数据
    items = await page.evaluate("""
        () => {
            const items = [];
            // 尝试常见的选择器模式
            const selectors = [
                '.product-item', '.product-card', '.goods-item',
                '[class*="productItem"]', '[class*="ProductItem"]',
                '.rank-item', '.rankItem',
                'table tbody tr', '.el-table__body tr',
                '[class*="table"] [class*="row"]',
            ];
            for (const sel of selectors) {
                const els = document.querySelectorAll(sel);
                if (els.length > 0) {
                    for (const el of els) {
                        const text = el.textContent?.trim().substring(0, 300);
                        if (text && text.length > 10) {
                            items.push({
                                selector: sel,
                                text: text,
                                html: el.innerHTML?.substring(0, 500),
                            });
                        }
                    }
                    if (items.length > 0) break;
                }
            }
            return items.slice(0, size);
        }
    """)

    print(f"  DOM 提取: {len(items)} 条")
    for item in items[:5]:
        print(f"    [{item.get('selector','?')}] {item.get('text','')[:150]}")
    return items


async def main():
    from playwright.async_api import async_playwright

    ts = datetime.now(CST).strftime("%Y%m%d_%H%M%S")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--start-maximized"])
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        print("=" * 60)
        print("请登录蝉妈妈")
        print("=" * 60)
        await page.goto("https://www.chanmama.com/login")
        await asyncio.get_event_loop().run_in_executor(None, input, "登录后按 Enter...")

        # 测试商品搜索 DOM 提取
        print("\n搜索商品: 面膜")
        items = await scrape_product_search(page, "面膜", size=10)

        # 保存
        output_path = CAPTURE_DIR / f"dom_scrape_{ts}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        print(f"\n保存到: {output_path}")

        await browser.close()


asyncio.run(main())
