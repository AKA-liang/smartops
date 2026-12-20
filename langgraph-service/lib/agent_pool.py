"""Agent DB 连接池 — 用于写日志（非只读）"""
import os
import asyncio
import structlog
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import aiomysql
from lib.config import require_env

logger = structlog.get_logger()


class AgentPool:
    def __init__(self):
        self._pool: aiomysql.Pool | None = None

    async def init(self):
        url = require_env("AGENT_DB_URL")
        parsed = self._parse_url(url)
        self._pool = await aiomysql.create_pool(
            host=parsed["host"],
            port=parsed["port"],
            user=parsed["user"],
            password=parsed["password"],
            db=parsed["db"],
            minsize=1, maxsize=5,
            connect_timeout=3,
            autocommit=True,
        )
        logger.info("agent_pool_ready", host=parsed["host"])

    async def close(self):
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()

    async def execute(self, sql: str, params: tuple | None = None):
        if self._pool is None:
            await self.init()
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, params)
                return cur.lastrowid

    async def executemany(self, sql: str, params_list: list[tuple]) -> int:
        if self._pool is None:
            await self.init()
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                affected = await cur.executemany(sql, params_list)
                await conn.commit()
                return affected

    async def query(self, sql: str, params: tuple | None = None):
        if self._pool is None:
            await self.init()
        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql, params)
                return await cur.fetchall()

    def _parse_url(self, url: str) -> dict:
        from urllib.parse import urlparse, unquote
        u = urlparse(url)
        return {
            "host": u.hostname or "localhost",
            "port": u.port or 3306,
            "user": unquote(u.username) if u.username else "",
            "password": unquote(u.password) if u.password else "",
            "db": u.path.lstrip("/"),
        }


_agent_pool: AgentPool | None = None
_agent_pool_lock = asyncio.Lock()


async def get_agent_pool() -> AgentPool:
    global _agent_pool
    if _agent_pool is None:
        async with _agent_pool_lock:
            if _agent_pool is None:
                _agent_pool = AgentPool()
                await _agent_pool.init()
    return _agent_pool
