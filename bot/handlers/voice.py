from __future__ import annotations

from aiogram import Router, F
from aiogram.types import Message
from loguru import logger

from bot.filters.private import IsPrivateChat
from bot.utils.voice_processor import voice_processor
from bot.utils.ai_router import ai_router
from bot.utils.openai_client import Message as CtxMessage
from database.repositories.user import UserRepository
from database.repositories.message import MessageRepository
from config.settings import settings

router = Router()
router.message.filter(IsPrivateChat())


@router.message(F.voice | F.audio)
async def handle_voice(
    message: Message,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    voice = message.voice or message.audio
    if voice is None:
        return

    user, _ = await user_repo.get_or_create(
        telegram_id=tg_user.id,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
    )

    if user.is_blocked:
        await message.answer("🚫 Вы заблокированы.")
        return

    duration = getattr(voice, "duration", 0) or 0

    status_msg = await message.answer("🎙 Распознаю голосовое сообщение...")

    # ─── Транскрибация ───────────────────────────────────────────────
    try:
        transcript = await voice_processor.download_and_transcribe(
            bot_token=message.bot.token,  # type: ignore[union-attr]
            file_id=voice.file_id,
            duration=duration,
        )
    except ValueError as e:
        await status_msg.edit_text(f"⚠️ {e}")
        return
    except Exception:
        logger.exception(f"Voice transcription error | user_id={tg_user.id}")
        await status_msg.edit_text("❌ Не удалось распознать голосовое сообщение.")
        return

    if not transcript:
        await status_msg.edit_text("🤔 Не удалось распознать речь. Попробуйте ещё раз.")
        return

    await status_msg.edit_text(
        f"🎙 <i>Распознано:</i>\n<blockquote>{transcript}</blockquote>\n\n"
        f"⏳ Генерирую ответ..."
    )

    # ─── GPT-ответ ───────────────────────────────────────────────────
    dialog = await message_repo.get_or_create_active_dialog(user.id)
    history_records = await message_repo.get_dialog_history(
        dialog_id=dialog.id, limit=settings.context_depth
    )
    history = [CtxMessage(role=r.role, content=r.content) for r in history_records]

    model_key = user.preferred_model or settings.openai_model

    try:
        response, tokens = await ai_router.chat(
            model_key=model_key,
            user_message=transcript,
            history=history,
        )
    except Exception:
        logger.exception(f"AI error after voice | user_id={tg_user.id}")
        await status_msg.edit_text("❌ Ошибка при генерации ответа.")
        return

    # ─── Сохраняем в БД ──────────────────────────────────────────────
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="user",
        content=transcript,
        tokens_used=0,
        media_type="voice",
        media_file_id=voice.file_id,
    )
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="assistant",
        content=response,
        tokens_used=tokens,
    )

    # ─── Финальный ответ ─────────────────────────────────────────────
    full_text = (
        f"🎙 <i>Вы сказали:</i>\n<blockquote>{transcript}</blockquote>\n\n"
        f"{response}"
    )
    for chunk in _split(full_text):
        await status_msg.edit_text(chunk)
        status_msg = None  # остальные chunks — новые сообщения
        if status_msg is None:
            break
    if status_msg is not None:
        await status_msg.edit_text(full_text)
    else:
        # Если chunks > 1 — отправляем новым сообщением
        for chunk in _split(full_text)[1:]:
            await message.answer(chunk)


def _split(text: str, size: int = 4096) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]
