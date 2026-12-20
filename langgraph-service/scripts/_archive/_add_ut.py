from pymilvus import MilvusClient, DataType
mc = MilvusClient(uri="http://127.0.0.1:19530")

# Force create the update_time field by upserting a sample
import time
now = int(time.time()) - 86400 * 365  # set to old timestamp to not affect queries

sample = mc.query(
    collection_name="products",
    filter='product_id > "0"',
    output_fields=["product_id", "product_name", "category", "sub_category",
                   "brand", "status", "list_price", "commission_rate",
                   "sales_volume_30d", "positive_rate", "supplier_region",
                   "shelf_time", "description_text", "description_vec"],
    limit=1000
)

print(f"Read {len(sample)} records, adding update_time={now}")
for s in sample:
    s["update_time"] = now

# Batch upsert
BATCH = 200
for i in range(0, len(sample), BATCH):
    batch = sample[i:i+BATCH]
    mc.upsert(collection_name="products", data=batch)
    print(f"  {i+len(batch)}/{len(sample)}")

print(f"Done: {len(sample)} records with update_time field")

# Create index
from pymilvus import IndexType
index_params = mc.prepare_index_params()
index_params.add_index(
    field_name="update_time",
    index_type="STL_SORT"
)
mc.create_index(
    collection_name="products",
    field_name="update_time",
    index_params=index_params,
    index_name="idx_update_time"
)
print("Index created")
