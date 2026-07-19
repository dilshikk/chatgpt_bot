from __future__ import annotations

import asyncpg
from asyncpg import Pool, Connection


class BaseRepository:
    """Базовый репозиторий. Все операции — через пул asyncpg."""

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    async def _fetchrow(self, query: str, *args) -> asyncpg.Record | None:
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def _fetch(self, query: str, *args) -> list[asyncpg.Record]:
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, *args)

    async def _execute(self, query: str, *args) -> str:
        async with self._pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def _fetchval(self, query: str, *args) -> object:
        async with self._pool.acquire() as conn:
            return await conn.fetchval(query, *args)
