"""共享依赖 — routers 统一从此获取连接池/Redis/熔断器"""
import os
import redis.asyncio as aioredis
from lib.rate_limiter import RateLimiter, SearchCache
from lib.circuit_breaker import CircuitBreaker

_redis: aioredis.Redis | None = None
_rate_limiter: RateLimiter | None = None
_search_cache: SearchCache | None = None
_circuit_breaker: CircuitBreaker | None = None


async def init_deps():
    global _redis, _rate_limiter, _search_cache, _circuit_breaker
    _redis = aioredis.from_url(os.environ.get("REDIS_URL", "redis://127.0.0.1:6379"))
    _rate_limiter = RateLimiter(_redis)
    _search_cache = SearchCache(_redis)
    _circuit_breaker = CircuitBreaker(_redis)


async def close_deps():
    if _redis:
        await _redis.close()


def get_redis() -> aioredis.Redis:
    return _redis


def get_rate_limiter() -> RateLimiter:
    return _rate_limiter


def get_circuit_breaker() -> CircuitBreaker:
    return _circuit_breaker


def get_search_cache() -> SearchCache:
    return _search_cache
