from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery

from bot.filters.admin import IsAdmin
from bot.keyboards.admin import admin_panel_keyboard
from database.repositories.stats import StatsRepository

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

PANEL_TEXT = (
    "🛠 <b>Админ-панель</b>\n\n"
    "Выберите раздел:"
)


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    await message.answer(PANEL_TEXT, reply_markup=admin_panel_keyboard())


@router.callback_query(lambda c: c.data == "adm:panel")
async def cb_panel(callback: CallbackQuery) -> None:
    await callback.message.edit_text(  # type: ignore[union-attr]
        PANEL_TEXT, reply_markup=admin_panel_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "adm:refresh")
async def cb_refresh(callback: CallbackQuery, stats_repo: StatsRepository) -> None:
    s = await stats_repo.get_global_stats()
    text = _format_mini_stats(s)
    await callback.message.edit_text(  # type: ignore[union-attr]
        text, reply_markup=admin_panel_keyboard()
    )
    await callback.answer("Обновлено ✅")


def _format_mini_stats(s) -> str:
    return (
        "🛠 <b>Админ-панель</b>\n\n"
        f"👥 Пользователей: <b>{s.total_users:,}</b> "
        f"(+{s.new_today} сегодня)\n"
        f"💬 Сообщений сегодня: <b>{s.messages_today:,}</b>\n"
        f"🔢 Токенов сегодня: <b>{s.tokens_today:,}</b>\n\n"
        "Выберите раздел:"
    )
