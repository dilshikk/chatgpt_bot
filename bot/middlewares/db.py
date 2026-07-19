from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from database import get_user_repo, get_message_repo, get_stats_repo


class DatabaseMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        data["user_repo"]    = get_user_repo()
        data["message_repo"] = get_message_repo()
        data["stats_repo"]   = get_stats_repo()
        return await handler(event, data)
