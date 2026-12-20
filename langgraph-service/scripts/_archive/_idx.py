from pymilvus import MilvusClient
mc = MilvusClient(uri="http://127.0.0.1:19530")

# Check if update_time field exists on a few records
sample = mc.query(
    collection_name="products",
    filter='product_id > "0"',
    output_fields=["product_id", "update_time"],
    limit=3
)
for s in sample:
    print(s)

# Create index
try:
    mc.create_index(
        collection_name="products",
        field_name="update_time",
        index_name="idx_update_time",
        index_type="STL_SORT"
    )
    print("Index created OK")
except Exception as e:
    err = str(e)
    if "already" in err.lower() or "duplicate" in err.lower():
        print("Index already exists")
    else:
        print(f"Error: {err}")
