from dotenv import load_dotenv

load_dotenv()

import os
import sys

from pymilvus import DataType, MilvusClient

COLLECTION_NAME = os.environ.get("MILVUS_PRODUCTS_COLLECTION", "products_v2")
VECTOR_DIM = 2048
REQUIRED_FIELDS = {
    "source_row_id",
    "product_id",
    "product_name",
    "category",
    "shop_name",
    "status",
    "source_update_time",
    "description_hash",
    "description_text",
    "description_vec",
}

host = os.environ.get("MILVUS_HOST", "127.0.0.1")
port = int(os.environ.get("MILVUS_PORT", "19530"))
client = MilvusClient(uri=f"http://{host}:{port}")

FORCE = "--force" in sys.argv


def _existing_fields() -> set[str]:
    desc = client.describe_collection(COLLECTION_NAME)
    return {f.get("name") for f in desc.get("fields", []) if isinstance(f, dict)}


if client.has_collection(COLLECTION_NAME):
    stats = client.get_collection_stats(COLLECTION_NAME)
    row_count = int(stats.get("row_count", 0) or 0)

    if not FORCE:
        missing = sorted(REQUIRED_FIELDS - _existing_fields())
        if missing:
            print(f"Collection {COLLECTION_NAME} exists but is missing fields: {missing}")
            print("Run with --force only if you intentionally want to drop and recreate it.")
            sys.exit(1)
        print(f"Collection {COLLECTION_NAME} already exists with {row_count} rows; leaving it unchanged.")
        sys.exit(0)

    client.drop_collection(COLLECTION_NAME)
    print(f"Dropped existing collection {COLLECTION_NAME} with {row_count} rows.")

schema = client.create_schema(enable_dynamic_field=True)
schema.add_field(field_name="source_row_id", datatype=DataType.INT64, is_primary=True)
schema.add_field(field_name="product_id", datatype=DataType.VARCHAR, max_length=64)
schema.add_field(field_name="product_name", datatype=DataType.VARCHAR, max_length=256)
schema.add_field(field_name="category", datatype=DataType.VARCHAR, max_length=128)
schema.add_field(field_name="shop_name", datatype=DataType.VARCHAR, max_length=256)
schema.add_field(field_name="status", datatype=DataType.VARCHAR, max_length=32)
schema.add_field(field_name="source_update_time", datatype=DataType.INT64)
schema.add_field(field_name="description_hash", datatype=DataType.VARCHAR, max_length=32)
schema.add_field(field_name="description_text", datatype=DataType.VARCHAR, max_length=4096)
schema.add_field(field_name="description_vec", datatype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM)

client.create_collection(
    collection_name=COLLECTION_NAME,
    schema=schema,
)

index_params = client.prepare_index_params()
index_params.add_index(
    field_name="description_vec",
    index_type="IVF_FLAT",
    metric_type="COSINE",
    params={"nlist": 1024},
)
client.create_index(COLLECTION_NAME, index_params)
client.load_collection(COLLECTION_NAME)

print(f"Collection {COLLECTION_NAME} created.")
