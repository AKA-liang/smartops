# -*- coding: utf-8 -*-
from pymilvus import MilvusClient
mc = MilvusClient(uri="http://127.0.0.1:19530")
stats = mc.get_collection_stats("products")
print(f"Total: {stats}")
# sample status values
samples = mc.query(collection_name="products", filter='product_id > "0"', output_fields=["product_id", "status"], limit=20)
statuses = {}
for s in samples:
    st = s.get("status", "unknown")
    statuses[st] = statuses.get(st, 0) + 1
print(f"Status distribution in sample: {statuses}")
for s in samples[:5]:
    print(s)
