from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery

from bot.filters.admin import IsAdmin
from bot.keyboards.admin import back_to_panel_keyboard
from database.repositories.stats import StatsRepository

router = Router()
router.callback_query.filter(IsAdmin())


@router.callback_query(lambda c: c.data == "adm:stats")
async def cb_stats(callback: CallbackQuery, stats_repo: StatsRepository) -> None:
    await callback.answer("Загружаю статистику...")
    s = await stats_repo.get_global_stats()

    text = (
        "📊 <b>Статистика бота</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        "👥 <b>Пользователи</b>\n"
        f"  Всего:          <b>{s.total_users:,}</b>\n"
        f"  Активны сегодня: <b>{s.active_today:,}</b>\n"
        f"  Активны за неделю: <b>{s.active_week:,}</b>\n"
        f"  Новых сегодня:  <b>{s.new_today:,}</b>\n"
        f"  Новых за неделю: <b>{s.new_week:,}</b>\n"
        f"  Заблокировано:  <b>{s.blocked_users:,}</b>\n\n"

        "💬 <b>Сообщения</b>\n"
        f"  Всего:          <b>{s.total_messages:,}</b>\n"
        f"  Сегодня:        <b>{s.messages_today:,}</b>\n\n"

        "🔢 <b>Токены (OpenAI)</b>\n"
        f"  Всего:          <b>{s.total_tokens:,}</b>\n"
        f"  Сегодня:        <b>{s.tokens_today:,}</b>\n"
    )

    await callback.message.edit_text(  # type: ignore[union-attr]
        text, reply_markup=back_to_panel_keyboard()
    )
