from pymilvus import MilvusClient
mc = MilvusClient(uri="http://127.0.0.1:19530")

# Check the updated records
sample = mc.query(
    collection_name="products",
    filter="product_id >= \"100\" and product_id < \"2000\"",
    output_fields=["product_id", "update_time"],
    limit=5
)
print("Sample:", sample)

# Reload collection to register dynamic fields
mc.release_collection("products")
mc.load_collection("products")
print("Collection reloaded")

# Create index
index_params = mc.prepare_index_params()
index_params.add_index(
    field_name="update_time",
    index_name="idx_update_time",
    index_type="STL_SORT"
)
mc.create_index(collection_name="products", index_params=index_params)
print("Index created")

for idx in mc.list_indexes("products"):
    print("Index:", idx)
