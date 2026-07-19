from __future__ import annotations

import redis.asyncio as aioredis
from redis.asyncio import Redis
from loguru import logger

from config.settings import settings

_redis: Redis | None = None


async def create_redis() -> Redis:
    global _redis
    _redis = aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
        socket_connect_timeout=5,
        socket_timeout=5,
        retry_on_timeout=True,
    )
    # Проверяем соединение
    await _redis.ping()
    logger.info(f"Redis connected | url={settings.redis_url}")
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis:
        await _redis.aclose()
        _redis = None
        logger.info("Redis connection closed.")


def get_redis() -> Redis:
    if _redis is None:
        raise RuntimeError("Redis not initialized. Call create_redis() first.")
    return _redis
