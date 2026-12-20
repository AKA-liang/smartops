import time
import redis.asyncio as redis
import structlog

logger = structlog.get_logger()


class RateLimiter:
    def __init__(self, r: redis.Redis):
        self._r = r

    async def check(self, user_id: str, limit: int = 10, window_sec: int = 60) -> bool:
        window_key = str(int(time.time() // window_sec))
        key = f"rate:user:{user_id}:{window_key}"
        count = await self._r.incr(key)
        if count == 1:
            await self._r.expire(key, window_sec + 1)
        if count > limit:
            logger.warning("rate_limited", user_id=user_id, count=count, limit=limit)
            return False
        return True


class SearchCache:
    """缓存搜索结果，避免重复查询"""

    def __init__(self, r: redis.Redis):
        self._r = r

    @staticmethod
    def _cache_key(prefix: str, *args: str) -> str:
        import hashlib
        payload = "|".join(args)
        digest = hashlib.md5(payload.encode()).hexdigest()
        return f"{prefix}:{digest}"

    async def get(self, cache_type: str, *args: str) -> str | None:
        key = self._cache_key(cache_type, *args)
        return await self._r.get(key)

    async def set(self, cache_type: str, ttl: int, value: str, *args: str):
        key = self._cache_key(cache_type, *args)
        await self._r.setex(key, ttl, value)


class CacheTTL:
    SEARCH_INTERNAL = 300
    SEARCH_WEB = 600
    STATS = 3600
    EMBEDDING = 86400
    RATE_LIMIT = 60
