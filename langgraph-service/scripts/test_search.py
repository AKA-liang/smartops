import asyncio, sys, json
sys.path.insert(0, ".")

async def main():
    from tools.search_internal import _handler
    result = await _handler({"query": "橡胶洞洞鞋女生增高包邮", "top_k": 5})
    print(f"Success: {result.get('success')}")
    print(f"Candidates: {result.get('total_candidates')}")
    print(f"Online: {result.get('online_count')}")
    print(f"Message: {result.get('message')}")
    print(f"Report: {result.get('report_file')}")
    data = result.get("data", [])
    print(f"\nTop {len(data)}:")
    for i, d in enumerate(data):
        score = d.get("score", "?")
        pname = (d.get("product_name","") or "")[:50]
        print(f"  #{i+1} [{d.get('product_id')}] score={score} | {pname}")
        bd = d.get("score_breakdown", {})
        if bd:
            print(f"      sales={bd.get('sales_weight')} comm={bd.get('commission_weight')} rating={bd.get('rating_weight')} price={bd.get('price_weight')}")

asyncio.run(main())
