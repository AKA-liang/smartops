from pymilvus import MilvusClient
mc = MilvusClient(uri="http://127.0.0.1:19530")

# Create update_time field via upsert
mc.upsert(collection_name="products", data=[{
    "product_id": "__init__",
    "product_name": "init", "category": "init", "sub_category": "",
    "brand": "init", "status": "下架", "list_price": 0.0,
    "commission_rate": 0.0, "sales_volume_30d": 0,
    "positive_rate": 0.0, "supplier_region": "", "shelf_time": 0,
    "description_text": "init",
    "description_vec": [0.0]*2048,
    "update_time": 0,
}])
print("update_time field seeded")

# Create index
mc.create_index(
    collection_name="products",
    field_name="update_time",
    index_name="idx_update_time",
    index_type="STL_SORT"
)
print("Index created")

# Remove init record
mc.delete(collection_name="products", filter='product_id == "__init__"')
print("Init removed")

# Verify
for idx in mc.list_indexes("products"):
    print(f"Index: {idx}")
