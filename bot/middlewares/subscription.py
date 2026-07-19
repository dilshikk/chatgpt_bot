from __future__ import annotations

import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject
from loguru import logger

from cache import get_redis, K
from database import get_user_repo
from database.repositories.subscription import SubscriptionRepository, Plan
from config.settings import settings


class SubscriptionMiddleware(BaseMiddleware):
    """
    Проверяет дневные лимиты пользователя через Redis-счётчики.
    Инжектирует plan и subscription_repo в data хендлера.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message) or not event.text and not event.voice and not event.photo and not event.document:
            return await handler(event, data)

        tg_user = event.from_user
        if tg_user is None:
            return await handler(event, data)

        from database.connection import get_pool
        sub_repo = SubscriptionRepository(get_pool())
        data["sub_repo"] = sub_repo

        # Получаем пользователя
        user_repo = get_user_repo()
        user = await user_repo.get_by_telegram_id(tg_user.id)
        if not user:
            return await handler(event, data)

        # Получаем активную подписку и план
        subscription = await sub_repo.get_active_subscription(user.id)
        plan: Plan | None = None

        if subscription:
            plan = await sub_repo.get_plan(subscription.plan_id)
        else:
            plan = await sub_repo.get_plan_by_slug("free")

        data["current_plan"] = plan
        data["current_subscription"] = subscription

        if plan is None:
            return await handler(event, data)

        # Проверяем дневной лимит сообщений через Redis
        redis = get_redis()
        msg_key = K.daily_messages(user.id)

        daily_count = await redis.get(msg_key)
        daily_count = int(daily_count) if daily_count else 0

        if plan.slug != "unlimited" and daily_count >= plan.daily_messages:
            await event.answer(
                f"⚠️ <b>Дневной лимит исчерпан</b>\n\n"
                f"Ваш тариф <b>{plan.name}</b>: {plan.daily_messages} сообщений/день.\n\n"
                f"🔄 Обновите подписку командой /subscribe",
            )
            return None

        return await handler(event, data)
