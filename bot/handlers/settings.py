from __future__ import annotations

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, Message,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger

from bot.filters.private import IsPrivateChat
from bot.utils.ai_router import get_available_models
from database.repositories.user import UserRepository

router = Router()
router.message.filter(IsPrivateChat())


STYLE_OPTIONS: dict[str, str] = {
    "balanced":  "⚖️ Сбалансированный",
    "concise":   "⚡ Краткий",
    "detailed":  "📚 Подробный",
    "friendly":  "😊 Дружелюбный",
    "formal":    "👔 Формальный",
}

STYLE_PROMPTS: dict[str, str] = {
    "balanced":  "You are a helpful assistant. Answer clearly and concisely.",
    "concise":   "You are a helpful assistant. Give very short, direct answers. No fluff.",
    "detailed":  "You are a helpful assistant. Give thorough, detailed explanations with examples.",
    "friendly":  "You are a friendly, cheerful assistant. Use casual language and be warm.",
    "formal":    "You are a professional assistant. Use formal language and structured responses.",
}


class SettingsStates(StatesGroup):
    main    = State()
    model   = State()
    style   = State()


def settings_main_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🤖 Выбрать модель AI",    callback_data="cfg:model")
    builder.button(text="✍️ Стиль ответов",         callback_data="cfg:style")
    builder.button(text="📊 Моя статистика",         callback_data="cfg:mystats")
    builder.button(text="❌ Закрыть",               callback_data="cfg:close")
    builder.adjust(2, 1, 1)
    return builder.as_markup()


def models_keyboard(current_model: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key, info in get_available_models():
        check = "✅ " if key == current_model else ""
        builder.button(
            text=f"{check}{info.label}",
            callback_data=f"cfg:model:{key}",
        )
    builder.button(text="◀️ Назад", callback_data="cfg:back")
    builder.adjust(1)
    return builder.as_markup()


def style_keyboard(current_style: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key, label in STYLE_OPTIONS.items():
        check = "✅ " if key == current_style else ""
        builder.button(text=f"{check}{label}", callback_data=f"cfg:style:{key}")
    builder.button(text="◀️ Назад", callback_data="cfg:back")
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup()


# ─── Хендлеры ────────────────────────────────────────────────────────────────

@router.message(Command("settings"))
async def cmd_settings(
    message: Message,
    user_repo: UserRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    user = await user_repo.get_by_telegram_id(tg_user.id)
    if not user:
        await message.answer("⚠️ Сначала запустите /start")
        return

    from bot.utils.ai_router import get_model
    model = get_model(user.preferred_model or "gpt-4o-mini")
    style_label = STYLE_OPTIONS.get(user.response_style or "balanced", "⚖️ Сбалансированный")

    await message.answer(
        f"⚙️ <b>Настройки</b>\n\n"
        f"🤖 Модель:  <b>{model.label}</b>\n"
        f"✍️ Стиль:   <b>{style_label}</b>",
        reply_markup=settings_main_keyboard(),
    )


@router.callback_query(F.data == "cfg:back")
async def cb_back(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    tg_user = callback.from_user
    user = await user_repo.get_by_telegram_id(tg_user.id)
    if not user:
        await callback.answer()
        return

    from bot.utils.ai_router import get_model
    model = get_model(user.preferred_model or "gpt-4o-mini")
    style_label = STYLE_OPTIONS.get(user.response_style or "balanced", "⚖️ Сбалансированный")

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"⚙️ <b>Настройки</b>\n\n"
        f"🤖 Модель:  <b>{model.label}</b>\n"
        f"✍️ Стиль:   <b>{style_label}</b>",
        reply_markup=settings_main_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "cfg:model")
async def cb_model_menu(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    user = await user_repo.get_by_telegram_id(callback.from_user.id)
    current = (user.preferred_model if user else None) or "gpt-4o-mini"

    models_text = "\n".join(
        f"• <b>{info.label}</b> — {info.description}"
        for _, info in get_available_models()
    )

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"🤖 <b>Выбор модели AI</b>\n\n{models_text}",
        reply_markup=models_keyboard(current),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cfg:model:"))
async def cb_model_select(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    model_key = callback.data.split(":", 2)[-1]  # type: ignore[union-attr]
    await user_repo.update_settings(
        telegram_id=callback.from_user.id,
        preferred_model=model_key,
    )

    from bot.utils.ai_router import get_model
    model = get_model(model_key)
    await callback.answer(f"✅ Модель изменена на {model.label}", show_alert=False)

    # Обновляем клавиатуру
    await callback.message.edit_reply_markup(  # type: ignore[union-attr]
        reply_markup=models_keyboard(model_key)
    )


@router.callback_query(F.data == "cfg:style")
async def cb_style_menu(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    user = await user_repo.get_by_telegram_id(callback.from_user.id)
    current = (user.response_style if user else None) or "balanced"

    await callback.message.edit_text(  # type: ignore[union-attr]
        "✍️ <b>Стиль ответов</b>\n\nВыберите как я должен отвечать:",
        reply_markup=style_keyboard(current),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cfg:style:"))
async def cb_style_select(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    style_key = callback.data.split(":", 2)[-1]  # type: ignore[union-attr]
    await user_repo.update_settings(
        telegram_id=callback.from_user.id,
        response_style=style_key,
    )
    label = STYLE_OPTIONS.get(style_key, style_key)
    await callback.answer(f"✅ Стиль: {label}", show_alert=False)
    await callback.message.edit_reply_markup(  # type: ignore[union-attr]
        reply_markup=style_keyboard(style_key)
    )


@router.callback_query(F.data == "cfg:mystats")
async def cb_my_stats(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    from database import get_message_repo
    user = await user_repo.get_by_telegram_id(callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    msg_repo = get_message_repo()
    msgs_today  = await msg_repo.count_user_messages_today(user.id)
    tokens_today = await msg_repo.count_user_tokens_today(user.id)
    limit = user.daily_limit or 100

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"📊 <b>Ваша статистика</b>\n\n"
        f"💬 Сообщений сегодня: <b>{msgs_today}</b> / {limit}\n"
        f"🔢 Токенов сегодня:   <b>{tokens_today:,}</b>\n"
        f"📅 Аккаунт с: {user.created_at.strftime('%d.%m.%Y')}",
        reply_markup=settings_main_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "cfg:close")
async def cb_close(callback: CallbackQuery) -> None:
    await callback.message.delete()  # type: ignore[union-attr]
    await callback.answer()
