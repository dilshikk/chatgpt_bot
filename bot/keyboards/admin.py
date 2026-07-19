from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def admin_panel_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Статистика",        callback_data="adm:stats")
    builder.button(text="👥 Пользователи",      callback_data="adm:users:0")
    builder.button(text="📢 Рассылка",          callback_data="adm:broadcast")
    builder.button(text="📋 Логи",              callback_data="adm:logs")
    builder.button(text="🔄 Обновить",          callback_data="adm:refresh")
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def back_to_panel_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Назад в панель", callback_data="adm:panel")
    return builder.as_markup()


def users_list_keyboard(
    users: list,
    offset: int,
    total: int,
    per_page: int = 10,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for user in users:
        label = f"{'🚫 ' if user.is_blocked else ''}{user.full_name}"
        builder.button(text=label, callback_data=f"adm:user:{user.telegram_id}")

    # Пагинация
    nav: list[tuple[str, str]] = []
    if offset > 0:
        nav.append(("◀️ Назад", f"adm:users:{offset - per_page}"))
    if offset + per_page < total:
        nav.append(("Вперёд ▶️", f"adm:users:{offset + per_page}"))

    for label, cb in nav:
        builder.button(text=label, callback_data=cb)

    builder.button(text="◀️ В панель", callback_data="adm:panel")
    builder.adjust(1, *([1] * len(nav)), 1)
    return builder.as_markup()


def user_actions_keyboard(telegram_id: int, is_blocked: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if is_blocked:
        builder.button(text="✅ Разблокировать", callback_data=f"adm:unblock:{telegram_id}")
    else:
        builder.button(text="🚫 Заблокировать",  callback_data=f"adm:block:{telegram_id}")
    builder.button(text="◀️ К списку",           callback_data="adm:users:0")
    builder.adjust(1)
    return builder.as_markup()


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить",  callback_data="adm:broadcast:confirm")
    builder.button(text="❌ Отмена",       callback_data="adm:broadcast:cancel")
    builder.adjust(2)
    return builder.as_markup()


def logs_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📄 Последние 50 строк", callback_data="adm:logs:tail")
    builder.button(text="⚠️ Только ошибки",      callback_data="adm:logs:errors")
    builder.button(text="◀️ В панель",           callback_data="adm:panel")
    builder.adjust(2, 1)
    return builder.as_markup()
