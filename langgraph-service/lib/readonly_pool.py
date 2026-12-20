import os
import asyncio
import structlog
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import aiomysql

logger = structlog.get_logger()


class ReadonlyPool:
    def __init__(self):
        self._pool: aiomysql.Pool | None = None

    async def init(self):
        url = os.environ.get("READONLY_DB_URL")
        if not url:
            raise RuntimeError("READONLY_DB_URL environment variable is required")
        parsed = self._parse_url(url)
        self._pool = await aiomysql.create_pool(
            host=parsed["host"],
            port=parsed["port"],
            user=parsed["user"],
            password=parsed["password"],
            db=parsed["db"],
            minsize=2,
            maxsize=10,
            connect_timeout=3,
            pool_recycle=3600,
            autocommit=True,
            init_command="SET SESSION max_execution_time = 30000;",
        )
        logger.info("readonly_pool_ready", host=parsed["host"], maxsize=10)

    async def close(self):
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[aiomysql.Connection, None]:
        if self._pool is None:
            raise RuntimeError("ReadonlyPool not initialized")
        conn = await self._pool.acquire()
        try:
            yield conn
        finally:
            await self._pool.release(conn)

    async def query(self, sql: str, params: tuple | None = None) -> list[dict]:
        async with self.connection() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql, params)
                return await cur.fetchall()

    async def query_one(self, sql: str, params: tuple | None = None) -> dict | None:
        async with self.connection() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql, params)
                return await cur.fetchone()

    def _parse_url(self, url: str) -> dict:
        # mysql://user:pass@host:port/db
        from urllib.parse import urlparse, unquote
        u = urlparse(url)
        return {
            "host": u.hostname or "localhost",
            "port": u.port or 3306,
            "user": unquote(u.username) if u.username else "",
            "password": unquote(u.password) if u.password else "",
            "db": u.path.lstrip("/"),
        }


_readonly_pool: ReadonlyPool | None = None
_readonly_pool_lock = asyncio.Lock()


async def get_readonly_pool() -> ReadonlyPool:
    global _readonly_pool
    async with _readonly_pool_lock:
        if _readonly_pool is None:
            pool = ReadonlyPool()
            await pool.init()
            _readonly_pool = pool
        return _readonly_pool


async def close_readonly_pool():
    global _readonly_pool
    async with _readonly_pool_lock:
        old_pool, _readonly_pool = _readonly_pool, None
    if old_pool is not None:
        await old_pool.close()
