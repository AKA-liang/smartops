# -*- coding: utf-8 -*-
from pymilvus import MilvusClient
mc = MilvusClient(uri="http://127.0.0.1:19530")
stats = mc.get_collection_stats("products")
print(f"Milvus: {stats}")
samples = mc.query(collection_name="products", filter='product_id > "0"', output_fields=["product_id", "status"], limit=10)
statuses = {}
for s in samples:
    st = s.get("status","?")
    statuses[st] = statuses.get(st, 0) + 1
print(f"Sample statuses: {statuses}")
