from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

from cache import get_redis, K


class RedisRateLimiter(BaseMiddleware):
    """
    Sliding window rate limiter через Redis.
    Заменяет in-memory ThrottlingMiddleware из Этапа 1.
    """

    def __init__(self, limit: float = 1.0, max_burst: int = 3) -> None:
        self.limit     = limit      # минимальный интервал (секунды)
        self.max_burst = max_burst  # разрешённых запросов подряд

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message) or event.from_user is None:
            return await handler(event, data)

        user_id = event.from_user.id
        key = K.rate_limit(user_id)
        now = time.time()

        redis = get_redis()

        # Используем Redis sorted set для sliding window
        pipe = redis.pipeline(transaction=True)
        # Удаляем записи старше window
        pipe.zremrangebyscore(key, 0, now - self.limit * self.max_burst)
        pipe.zcard(key)
        pipe.zadd(key, {str(now): now})
        pipe.expire(key, int(self.limit * self.max_burst) + 1)
        results = await pipe.execute()

        request_count = results[1]

        if request_count >= self.max_burst:
            wait = round(self.limit - (now % self.limit), 1)
            await event.answer(f"⏳ Слишком быстро. Подождите {wait} сек.")
            return None

        return await handler(event, data)
