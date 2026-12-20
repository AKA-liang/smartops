import asyncio
import os

import aiomysql
import structlog

from lib.config import require_env

logger = structlog.get_logger()

_pool: aiomysql.Pool | None = None
_lock = asyncio.Lock()


async def get_local_product_pool() -> aiomysql.Pool:
    global _pool
    async with _lock:
        if _pool is None:
            url = require_env("LOCAL_PRODUCT_DB_URL")
            from urllib.parse import urlparse, unquote as _unquote
            u = urlparse(url)
            _pool = await aiomysql.create_pool(
                host=u.hostname,
                port=u.port or 3306,
                user=_unquote(u.username) if u.username else "",
                password=_unquote(u.password) if u.password else "",
                db=u.path.lstrip("/"),
                minsize=2,
                maxsize=10,
                autocommit=True,
                connect_timeout=3,
                pool_recycle=3600,
            )
            logger.info("local_product_pool_ready", host=u.hostname, port=u.port, db=u.path.lstrip("/"))
        return _pool


async def close_local_product_pool():
    global _pool
    async with _lock:
        old_pool, _pool = _pool, None
    if old_pool is not None:
        old_pool.close()
        await old_pool.wait_closed()
        logger.info("local_product_pool_closed")
