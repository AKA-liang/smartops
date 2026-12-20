import os


def products_collection_name() -> str:
    return os.environ.get("MILVUS_PRODUCTS_COLLECTION", "products")
