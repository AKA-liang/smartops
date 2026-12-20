import os
import asyncio
import time as _time
import structlog
from typing import Any
from pymilvus import MilvusClient as _SyncClient
from lib.milvus_config import products_collection_name

logger = structlog.get_logger()

COLLECTION_NAME = products_collection_name()
VECTOR_DIM = 2048
METRIC_TYPE = "COSINE"
INDEX_TYPE = "IVF_FLAT"
NLIST = 1024
NPROBE = 16

# Milvus is a matcher, not a product-detail store. Product attributes are
# hydrated from the cloud SQL source after vector search returns source row ids.
OUTPUT_FIELDS = ["source_row_id", "product_id", "status"]


class MilvusClient:
    def __init__(self, host: str | None = None, port: int | None = None):
        host = host or os.environ.get("MILVUS_HOST", "localhost")
        port = port or int(os.environ.get("MILVUS_PORT", "19530"))
        self._uri = f"http://{host}:{port}"
        self._client: _SyncClient | None = None

    def _ensure_client(self):
        if self._client is None:
            self._client = _SyncClient(uri=self._uri)

    async def search(
        self, query_vector: list[float], top_k: int = 50, expr: str | None = None,
    ) -> list[dict[str, Any]]:
        t0 = _time.perf_counter()
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, self._search_sync, query_vector, top_k, expr)
        _ensure_milvus_log("search", len(result), int((_time.perf_counter() - t0) * 1000))
        return result

    def _search_sync(
        self, query_vector: list[float], top_k: int, expr: str | None,
    ) -> list[dict[str, Any]]:
        self._ensure_client()
        search_params = {
            "metric_type": METRIC_TYPE,
            "params": {"nprobe": NPROBE},
        }
        results = self._client.search(
            collection_name=COLLECTION_NAME,
            data=[query_vector],
            anns_field="description_vec",
            search_params=search_params,
            limit=top_k,
            output_fields=OUTPUT_FIELDS,
            filter=expr,
        )
        hits = []
        for hit in results[0]:
            entity = hit.get("entity", {}) or {}
            item = {"distance": hit["distance"]}
            item.update(entity)
            if not item.get("source_row_id") and hit.get("id") is not None:
                item["source_row_id"] = hit.get("id")
            hits.append(item)
        return hits

    async def upsert(self, rows: list[dict[str, Any]]):
        self._ensure_client()
        t0 = _time.perf_counter()
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(None, self._client.upsert, COLLECTION_NAME, rows)
        _ensure_milvus_log("upsert", len(rows), int((_time.perf_counter() - t0) * 1000))
        return result

    async def delete_by_ids(self, ids: list[str]):
        self._ensure_client()
        t0 = _time.perf_counter()
        loop = asyncio.get_running_loop()
        id_list = ",".join(str(int(item)) for item in ids if str(item).strip().isdigit())
        if not id_list:
            return None
        result = await loop.run_in_executor(
            None, self._client.delete, COLLECTION_NAME, f"source_row_id in [{id_list}]"
        )
        _ensure_milvus_log("delete", len(ids), int((_time.perf_counter() - t0) * 1000))
        return result

    async def count(self) -> int:
        self._ensure_client()
        loop = asyncio.get_running_loop()
        stats = await loop.run_in_executor(None, self._client.get_collection_stats, COLLECTION_NAME)
        return stats.get("row_count", 0)


class MilvusQueryBuilder:
    """构建 Milvus 标量过滤表达式"""

    @staticmethod
    def for_search(
        category: str | None = None,
        status: str | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        include_downranked: bool = False,
    ) -> str | None:
        parts = []

        if status and status not in {"全部", "all"}:
            status = {"online": "上架", "offline": "下架", "deleted": "删除"}.get(status, status)
            parts.append(f'status == "{status}"')

        if category:
            parts.append(f'category like "%{category}%"')

        if not include_downranked:
            pass

        return " and ".join(parts) if parts else None


def _ensure_milvus_log(operation: str, result_count: int, latency_ms: int, success: bool = True, error: str = ""):
    try:
        import asyncio as _asyncio
        _asyncio.ensure_future(_write_milvus_log(operation, result_count, latency_ms, success, error))
    except Exception:
        pass


async def _write_milvus_log(operation: str, result_count: int, latency_ms: int, success: bool, error: str):
    try:
        from lib.agent_pool import get_agent_pool
        pool = await get_agent_pool()
        await pool.execute(
            "INSERT INTO MilvusOpLog (operationType, collectionName, paramsJson, resultCount, latencyMs, success, errorMsg, createdAt) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, NOW(3))",
            (operation, COLLECTION_NAME, "", result_count, latency_ms, success, error),
        )
    except Exception:
        pass
