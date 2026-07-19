from __future__ import annotations

import time
from collections import defaultdict
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject
from loguru import logger


class ThrottlingMiddleware(BaseMiddleware):
    """
    Простой in-memory rate limiter.
    В Этапе 2 заменим на Redis-based с персистентностью.
    """

    def __init__(self, rate_limit: float = 1.0) -> None:
        """
        Args:
            rate_limit: Минимальный интервал между сообщениями (секунды).
        """
        self.rate_limit = rate_limit
        self._last_seen: dict[int, float] = defaultdict(float)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message) or event.from_user is None:
            return await handler(event, data)

        user_id = event.from_user.id
        now = time.monotonic()
        delta = now - self._last_seen[user_id]

        if delta < self.rate_limit:
            logger.warning(f"Throttled user_id={user_id}, delta={delta:.2f}s")
            await event.answer(
                f"⏳ Не так быстро! Подождите {self.rate_limit - delta:.1f} сек."
            )
            return None

        self._last_seen[user_id] = now
        return await handler(event, data)
