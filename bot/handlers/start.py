from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery
from loguru import logger

from bot.filters.private import IsPrivateChat
from bot.keyboards.main import main_menu_keyboard, confirm_new_dialog_keyboard
from database.repositories.user import UserRepository
from database.repositories.message import MessageRepository

router = Router()
router.message.filter(IsPrivateChat())


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    # Регистрация или получение пользователя
    user, is_new = await user_repo.get_or_create(
        telegram_id=tg_user.id,
        username=tg_user.username,
        first_name=tg_user.first_name,
        last_name=tg_user.last_name,
        language_code=tg_user.language_code or "ru",
    )

    # Создаём свежий диалог
    await message_repo.reset_dialog(user.id)

    greeting = "👋 С возвращением" if not is_new else "👋 Привет"
    name = user.full_name

    await message.answer(
        f"{greeting}, <b>{name}</b>!\n\n"
        f"Я — AI-ассистент на базе <b>ChatGPT</b>.\n"
        f"Просто напиши мне что-нибудь — я отвечу.\n\n"
        f"📌 /new — сбросить контекст диалога\n"
        f"📌 /help — справка\n"
        f"📌 /stats — ваша статистика",
        reply_markup=main_menu_keyboard(),
    )

    if is_new:
        logger.info(f"New user | telegram_id={tg_user.id} | name={name}")


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 <b>Справка</b>\n\n"
        "• Просто напишите сообщение — я отвечу\n"
        "• /new — начать новый диалог (сброс контекста)\n"
        "• /stats — ваша статистика использования\n\n"
        "🧠 Я помню контекст последних <b>20 сообщений</b> диалога.",
    )


@router.message(Command("new"))
async def cmd_new_dialog(message: Message) -> None:
    await message.answer(
        "🔄 Начать новый диалог?\nТекущая история будет закрыта.",
        reply_markup=confirm_new_dialog_keyboard(),
    )


@router.message(Command("stats"))
async def cmd_stats(
    message: Message,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    user = await user_repo.get_by_telegram_id(tg_user.id)
    if not user:
        await message.answer("⚠️ Сначала запустите бот командой /start")
        return

    msgs_today = await message_repo.count_user_messages_today(user.id)
    tokens_today = await message_repo.count_user_tokens_today(user.id)

    await message.answer(
        f"📊 <b>Ваша статистика</b>\n\n"
        f"👤 ID: <code>{tg_user.id}</code>\n"
        f"📅 Зарегистрирован: {user.created_at.strftime('%d.%m.%Y')}\n\n"
        f"<b>За последние 24 часа:</b>\n"
        f"💬 Сообщений: <b>{msgs_today}</b>\n"
        f"🔢 Токенов использовано: <b>{tokens_today:,}</b>",
    )


@router.callback_query(lambda c: c.data == "confirm_new_dialog")
async def confirm_new_dialog(
    callback: CallbackQuery,
    user_repo: UserRepository,
    message_repo: MessageRepository,
) -> None:
    tg_user = callback.from_user
    user = await user_repo.get_by_telegram_id(tg_user.id)
    if user:
        await message_repo.reset_dialog(user.id)

    await callback.message.edit_text("✅ Диалог сброшен. Начинаем с чистого листа!")  # type: ignore[union-attr]
    await callback.answer()


@router.callback_query(lambda c: c.data == "cancel_new_dialog")
async def cancel_new_dialog(callback: CallbackQuery) -> None:
    await callback.message.edit_text("❌ Отмена. Диалог продолжается.")  # type: ignore[union-attr]
    await callback.answer()
