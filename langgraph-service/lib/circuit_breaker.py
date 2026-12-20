import time
import asyncio
import redis.asyncio as redis
import structlog

logger = structlog.get_logger()


class CircuitBreaker:
    """两级熔断器：工具级 + 全局级"""

    def __init__(self, r: redis.Redis):
        self._r = r

    async def record_slow_query(self, key: str = "db", threshold: int = 5, window: int = 60):
        """记录一次慢事件，到达阈值自动熔断"""
        store_key = f"circuit:{key}:events"
        breaker_key = f"circuit:{key}:open"

        now = time.time()
        pipe = self._r.pipeline()
        pipe.zadd(store_key, {str(now): now})
        pipe.zremrangebyscore(store_key, 0, now - window)
        pipe.zcard(store_key)
        pipe.expire(store_key, window + 10)
        _, _, count, _ = await pipe.execute()

        if count >= threshold:
            ttl = window * 2
            await self._r.setex(breaker_key, ttl, "1")
            logger.error("circuit_breaker_open", key=key, count=count, threshold=threshold)

    async def record_llm_failure(self, threshold: int = 5, window: int = 120):
        """记录 LLM API 失败，全局熔断"""
        await self.record_slow_query(key="llm", threshold=threshold, window=window)

    async def is_open(self, key: str = "db") -> bool:
        return bool(await self._r.exists(f"circuit:{key}:open"))

    async def is_global_open(self) -> bool:
        return await self.is_open("llm")

    async def reset(self, key: str = "db"):
        await self._r.delete(f"circuit:{key}:events", f"circuit:{key}:open")
        logger.info("circuit_breaker_reset", key=key)

    async def status(self) -> dict:
        keys = ["db", "llm"]
        result = {}
        for k in keys:
            result[k] = {
                "open": await self.is_open(k),
                "event_count": await self._r.zcard(f"circuit:{k}:events") or 0,
            }
        return result
