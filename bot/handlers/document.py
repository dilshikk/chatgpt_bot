from __future__ import annotations

from aiogram import Router, F
from aiogram.types import Message
from loguru import logger

from bot.filters.private import IsPrivateChat
from bot.utils.file_processor import file_processor
from bot.utils.ai_router import ai_router
from bot.utils.openai_client import Message as CtxMessage
from database.repositories.user import UserRepository
from database.repositories.message import MessageRepository
from config.settings import settings

router = Router()
router.message.filter(IsPrivateChat())


@router.message(F.document)
async def handle_document(
    message: Message,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    doc = message.document
    if doc is None:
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

    status_msg = await message.answer(
        f"📄 Обрабатываю документ <b>{doc.file_name}</b>..."
    )

    # ─── Обработка файла ─────────────────────────────────────────────
    try:
        processed = await file_processor.process(
            bot_token=message.bot.token,  # type: ignore[union-attr]
            file_id=doc.file_id,
            filename=doc.file_name or "document",
            file_size=doc.file_size or 0,
            mime_type=doc.mime_type,
        )
    except ValueError as e:
        await status_msg.edit_text(f"⚠️ {e}")
        return
    except Exception:
        logger.exception(f"Document processing error | user_id={tg_user.id}")
        await status_msg.edit_text("❌ Не удалось обработать документ.")
        return

    truncated_note = (
        "\n⚠️ <i>(Текст обрезан до 12 000 символов)</i>"
        if processed.truncated else ""
    )

    await status_msg.edit_text(
        f"📄 Файл <b>{processed.filename}</b> прочитан "
        f"({processed.char_count:,} символов){truncated_note}\n\n"
        f"⏳ Анализирую содержимое..."
    )

    # ─── GPT-запрос с содержимым документа ───────────────────────────
    user_question = message.caption or "Проанализируй этот документ и кратко изложи основное содержание."

    prompt = (
        f"Документ: «{processed.filename}»\n\n"
        f"Содержимое:\n{processed.text}\n\n"
        f"Задание пользователя: {user_question}"
    )

    dialog = await message_repo.get_or_create_active_dialog(user.id)
    history_records = await message_repo.get_dialog_history(
        dialog_id=dialog.id, limit=settings.context_depth
    )
    history = [CtxMessage(role=r.role, content=r.content) for r in history_records]

    model_key = user.preferred_model or settings.openai_model

    try:
        response, tokens = await ai_router.chat(
            model_key=model_key,
            user_message=prompt,
            history=history,
        )
    except Exception:
        logger.exception(f"AI document analysis error | user_id={tg_user.id}")
        await status_msg.edit_text("❌ Ошибка при анализе документа.")
        return

    # ─── Сохраняем ───────────────────────────────────────────────────
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="user",
        content=f"[DOC:{processed.filename}] {user_question}",
        tokens_used=0,
        media_type="document",
        media_file_id=doc.file_id,
    )
    await message_repo.add_message(
        dialog_id=dialog.id,
        user_id=user.id,
        role="assistant",
        content=response,
        tokens_used=tokens,
    )

    for i, chunk in enumerate(
        [response[j : j + 4096] for j in range(0, len(response), 4096)]
    ):
        if i == 0:
            await status_msg.edit_text(chunk)
        else:
            await message.answer(chunk)
