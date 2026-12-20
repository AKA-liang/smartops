"""快速验证：同步 2 个品类到 MySQL"""
import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
import logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

from service.sync import ChanmamaSyncService, CATEGORY_KEYWORDS

# 覆盖只跑 2 个品类
svc = ChanmamaSyncService(db_url="mysql+pymysql://root:root_pass@127.0.0.1:3307/ecommerce")
svc.init_db()

original = dict(CATEGORY_KEYWORDS)
CATEGORY_KEYWORDS.clear()
CATEGORY_KEYWORDS["美妆护肤"] = original["美妆护肤"]
CATEGORY_KEYWORDS["食品饮料"] = original["食品饮料"]

stats = svc.sync_product_rank()

# 恢复
CATEGORY_KEYWORDS.clear()
CATEGORY_KEYWORDS.update(original)

# 打印验证
from sqlalchemy import text
with svc._session() as s:
    # 品类榜统计
    rows = s.execute(text(
        "SELECT category, COUNT(*) as cnt, MAX(day30_amount) as top_amt FROM chanmama_product_rank GROUP BY category ORDER BY cnt DESC"
    )).fetchall()
    print("\n=== MySQL 数据验证 ===")
    for r in rows:
        print(f"  {r[0]}: {r[1]} 商品 | Top ¥{float(r[2]):,.0f}")

    product_count = s.execute(text("SELECT COUNT(*) FROM chanmama_product")).scalar()
    log_count = s.execute(text("SELECT COUNT(*) FROM chanmama_sync_log")).scalar()
    print(f"\n  chanmama_product: {product_count} 条")
    print(f"  chanmama_sync_log: {log_count} 条")
