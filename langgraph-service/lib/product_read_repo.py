from dataclasses import dataclass
from typing import Any

import structlog

from lib.readonly_pool import get_readonly_pool

logger = structlog.get_logger()


@dataclass
class ProductReadResult:
    rows: list[dict]
    source: str

    @property
    def first(self) -> dict | None:
        return self.rows[0] if self.rows else None

    def metadata(self) -> dict[str, Any]:
        return {"data_source": self.source}


class ProductReadUnavailable(RuntimeError):
    pass


class ProductReadRepo:
    async def query(self, sql: str, params: tuple | list | None = None) -> ProductReadResult:
        try:
            pool = await get_readonly_pool()
            rows = await pool.query(sql, params)
            return ProductReadResult(rows=list(rows), source="cloud")
        except Exception as e:
            logger.warning("product_read_cloud_failed", error=str(e)[:200])
            raise ProductReadUnavailable(f"cloud product db unavailable: {str(e)[:160]}") from e

    async def query_one(self, sql: str, params: tuple | list | None = None) -> ProductReadResult:
        result = await self.query(sql, params)
        if len(result.rows) > 1:
            result.rows = result.rows[:1]
        return result


_repo = ProductReadRepo()


def get_product_read_repo() -> ProductReadRepo:
    return _repo
