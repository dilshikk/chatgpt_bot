from __future__ import annotations

from aiogram import Router, F
from aiogram.types import Message
from loguru import logger
from openai import RateLimitError, APIConnectionError

from bot.filters.private import IsPrivateChat
from bot.utils.openai_client import openai_client, Message as CtxMessage
from database.repositories.user import UserRepository
from database.repositories.message import MessageRepository
from config.settings import settings

router = Router()
router.message.filter(IsPrivateChat())

MAX_USER_MESSAGE_LEN = 4000
IGNORED_TEXTS = {"💬 Новый диалог", "⚙️ Настройки", "❓ Помощь", "📊 Статистика"}


@router.message(F.text)
async def handle_text_message(
    message: Message,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    text = message.text or ""

    if text in IGNORED_TEXTS:
        return

    if len(text) > MAX_USER_MESSAGE_LEN:
        await message.answer(
            f"⚠️ Сообщение слишком длинное. Максимум {MAX_USER_MESSAGE_LEN} символов."
        )
        return

    # Получаем пользователя из БД (регистрируем если нет)
    user, _ = await user_repo.get_or_create(
        telegram_id=tg_user.id,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
        language_code=tg_user.language_code or "ru",
    )

    if user.is_blocked:
        await message.answer("🚫 Вы заблокированы.")
        return

    # Получаем или создаём активный диалог
    dialog = await message_repo.get_or_create_active_dialog(user.id)

    # Загружаем историю из БД
    history_records = await message_repo.get_dialog_history(
        dialog_id=dialog.id,
        limit=settings.context_depth,
    )
    history = [CtxMessage(role=r.role, content=r.content) for r in history_records]

    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")  # type: ignore[union-attr]

    logger.info(
        f"Chat request | user_id={tg_user.id} | "
        f"dialog_id={dialog.id} | history_len={len(history)}"
    )

    # Запрос к OpenAI
    try:
        response, tokens_used = await openai_client.chat_with_tokens(
            user_message=text,
            history=history,
        )
    except RateLimitError:
        logger.warning(f"OpenAI RateLimitError | user_id={tg_user.id}")
        await message.answer("⚠️ Сервис перегружен. Попробуйте через 30 секунд.")
        return
    except APIConnectionError:
        logger.error(f"OpenAI connection error | user_id={tg_user.id}")
        await message.answer("🔴 Нет соединения с AI. Попробуйте позже.")
        return
    except Exception:
        logger.exception(f"Unexpected OpenAI error | user_id={tg_user.id}")
        await message.answer("❌ Произошла непредвиденная ошибка.")
        return

    # Сохраняем оба сообщения в БД
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="user",
        content=text,
        tokens_used=0,
    )
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="assistant",
        content=response,
        tokens_used=tokens_used,
    )

    # Отправляем ответ (с разбивкой если > 4096)
    for chunk in _split_text(response, chunk_size=4096):
        await message.answer(chunk)


def _split_text(text: str, chunk_size: int) -> list[str]:
    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]
