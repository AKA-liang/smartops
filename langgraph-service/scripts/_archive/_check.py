from pymilvus import MilvusClient
mc = MilvusClient(uri="http://127.0.0.1:19530")

# Quick check on the records we updated
sample = mc.query(
    collection_name="products",
    filter="product_id in [\"100\", \"10000\", \"100006\"]",
    output_fields=["product_id", "update_time"],
    limit=5
)
print("With update_time:", sample)

# Also try shelftime approach
sample2 = mc.query(
    collection_name="products",
    filter="product_id in [\"100\", \"10000\", \"100006\"]",
    output_fields=["product_id", "shelf_time"],
    limit=5
)
print("shelf_time:", sample2)
