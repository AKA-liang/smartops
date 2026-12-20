"""测试 /v1/product/detail 返回的完整数据结构"""
import io, sys, json, time
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from chanmama_client import ChanmamaClient

client = ChanmamaClient()

# 从 hot_products.json 加载 promotion_ids
data_dir = Path(__file__).parent / "data"
hot_path = data_dir / "hot_products.json"
products_by_cat = json.loads(hot_path.read_text("utf-8")).get("categories", {})

# 取每个品类前 3 个测试
test_pids = []
for cat, items in products_by_cat.items():
    for item in items[:3]:
        test_pids.append((cat, item["promotion_id"], item.get("title", "")))

print(f"测试 {len(test_pids)} 个商品\n")

# 获取详情
all_details = []
for cat, pid, title in test_pids:
    try:
        data = client.get("/v1/product/detail", params={"promotion_id": pid})
        inner = data.get("data", {})
        # 打印所有字段
        if len(all_details) == 0:
            print("字段列表:")
            for k, v in inner.items():
                vtype = type(v).__name__
                vpreview = str(v)[:80] if not isinstance(v, (dict, list)) else f"{vtype}(len={len(v)})"
                print(f"  {k}: {vtype} = {vpreview}")

        # 提取关键指标
        info = {
            "promotion_id": pid,
            "category": cat,
            "title": title,
            "amount_365_v2": inner.get("amount_365_v2"),
            "day30_amount": inner.get("day30_amount"),
            "day30_amount_v2": inner.get("day30_amount_v2"),
            "aweme_volume_365": inner.get("aweme_volume_365"),
            "creative_count": inner.get("creative_count"),
            "brand_name": inner.get("brand_name"),
            "brand_code": inner.get("brand_code"),
        }
        all_details.append(info)
        print(f"\n  [{cat}] {title[:40]}")
        for k, v in info.items():
            if k not in ("promotion_id", "category", "title"):
                print(f"    {k}: {v}")
        time.sleep(0.3)
    except Exception as e:
        print(f"  [{cat}] {pid}: {e}")

print(f"\n总计获取 {len(all_details)} 个商品详情")
