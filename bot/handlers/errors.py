from aiogram import Router
from aiogram.types import ErrorEvent
from loguru import logger

from config.settings import settings

router = Router()


@router.errors()
async def global_error_handler(event: ErrorEvent) -> None:
    """Глобальный обработчик необработанных исключений в хендлерах."""
    logger.exception(
        f"Unhandled exception | update_id={event.update.update_id}",
        exc_info=event.exception,
    )

    # Пытаемся уведомить пользователя
    update = event.update
    message = update.message or (
        update.callback_query.message if update.callback_query else None
    )

    if message:
        try:
            await message.answer(
                "❌ Произошла внутренняя ошибка. Попробуйте ещё раз."
            )
        except Exception:
            pass  # если даже ответить не получилось — молча игнорируем
