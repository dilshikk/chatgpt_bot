from __future__ import annotations

import base64

from aiogram import Router, F
from aiogram.types import Message
from loguru import logger

from bot.filters.private import IsPrivateChat
from bot.utils.ai_router import ai_router, get_model
from bot.utils.voice_processor import VoiceProcessor   # _download переиспользуем
from database.repositories.user import UserRepository
from database.repositories.message import MessageRepository
from config.settings import settings

router = Router()
router.message.filter(IsPrivateChat())

_downloader = VoiceProcessor()


@router.message(F.photo)
async def handle_photo(
    message: Message,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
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

    # Берём фото в наибольшем разрешении
    photo = message.photo[-1]
    caption = message.caption or "Что изображено на этом фото? Опиши подробно."

    # Проверяем размер
    if photo.file_size and photo.file_size > settings.max_image_bytes:
        await message.answer(
            f"⚠️ Изображение слишком большое. "
            f"Максимум {settings.max_image_size_mb} МБ."
        )
        return

    status_msg = await message.answer("🖼 Анализирую изображение...")

    # ─── Скачиваем и кодируем в base64 ───────────────────────────────
    try:
        raw = await _downloader._download(
            message.bot.token,  # type: ignore[union-attr]
            photo.file_id,
        )
        image_b64 = base64.b64encode(raw).decode()
    except Exception:
        logger.exception(f"Image download error | user_id={tg_user.id}")
        await status_msg.edit_text("❌ Не удалось скачать изображение.")
        return

    # ─── Vision запрос ───────────────────────────────────────────────
    model_key = user.preferred_model or "gpt-4o"
    model_info = get_model(model_key)

    # Если выбранная модель не поддерживает vision — используем gpt-4o
    if not model_info.supports_vision:
        model_key = "gpt-4o"

    try:
        response, tokens = await ai_router.chat_with_image(
            model_key=model_key,
            user_message=caption,
            image_base64=image_b64,
            image_mime="image/jpeg",
        )
    except Exception:
        logger.exception(f"Vision error | user_id={tg_user.id}")
        await status_msg.edit_text("❌ Ошибка при анализе изображения.")
        return

    # ─── Сохраняем ───────────────────────────────────────────────────
    dialog = await message_repo.get_or_create_active_dialog(user.id)
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="user",
        content=f"[IMAGE] {caption}",
        tokens_used=0,
        media_type="image",
        media_file_id=photo.file_id,
    )
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="assistant",
        content=response,
        tokens_used=tokens,
    )

    await status_msg.edit_text(response)
