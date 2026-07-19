from __future__ import annotations

from aiogram import Router, F
from aiogram.types import CallbackQuery

from bot.filters.admin import IsAdmin
from bot.keyboards.admin import users_list_keyboard, user_actions_keyboard, back_to_panel_keyboard
from database.repositories.user import UserRepository

router = Router()
router.callback_query.filter(IsAdmin())

PER_PAGE = 10


@router.callback_query(F.data.startswith("adm:users:"))
async def cb_users_list(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    offset = int(callback.data.split(":")[-1])  # type: ignore[union-attr]
    total = await user_repo.count_total()
    users = await user_repo.get_paginated(limit=PER_PAGE, offset=offset)

    text = (
        f"👥 <b>Пользователи</b> "
        f"({offset + 1}–{min(offset + PER_PAGE, total)} из {total})\n\n"
    )
    for u in users:
        status = "🚫" if u.is_blocked else "✅"
        last = u.last_active_at.strftime("%d.%m %H:%M") if u.last_active_at else "—"
        text += f"{status} {u.full_name} | <code>{u.telegram_id}</code> | {last}\n"

    await callback.message.edit_text(  # type: ignore[union-attr]
        text,
        reply_markup=users_list_keyboard(users, offset, total, PER_PAGE),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:user:"))
async def cb_user_detail(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    telegram_id = int(callback.data.split(":")[-1])  # type: ignore[union-attr]
    user = await user_repo.get_by_telegram_id(telegram_id)

    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    status = "🚫 Заблокирован" if user.is_blocked else "✅ Активен"
    last = user.last_active_at.strftime("%d.%m.%Y %H:%M") if user.last_active_at else "—"

    text = (
        f"👤 <b>Пользователь</b>\n\n"
        f"ID: <code>{user.telegram_id}</code>\n"
        f"Имя: {user.full_name}\n"
        f"Username: {'@' + user.username if user.username else '—'}\n"
        f"Язык: {user.language_code}\n"
        f"Статус: {status}\n"
        f"Последняя активность: {last}\n"
        f"Зарегистрирован: {user.created_at.strftime('%d.%m.%Y %H:%M')}\n"
    )

    await callback.message.edit_text(  # type: ignore[union-attr]
        text,
        reply_markup=user_actions_keyboard(telegram_id, user.is_blocked),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:block:"))
async def cb_block_user(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    telegram_id = int(callback.data.split(":")[-1])  # type: ignore[union-attr]
    await user_repo.set_blocked(telegram_id, True)
    await callback.answer("🚫 Пользователь заблокирован", show_alert=True)

    # Обновляем карточку
    user = await user_repo.get_by_telegram_id(telegram_id)
    if user:
        await callback.message.edit_reply_markup(  # type: ignore[union-attr]
            reply_markup=user_actions_keyboard(telegram_id, user.is_blocked)
        )


@router.callback_query(F.data.startswith("adm:unblock:"))
async def cb_unblock_user(
    callback: CallbackQuery,
    user_repo: UserRepository,
) -> None:
    telegram_id = int(callback.data.split(":")[-1])  # type: ignore[union-attr]
    await user_repo.set_blocked(telegram_id, False)
    await callback.answer("✅ Пользователь разблокирован", show_alert=True)

    user = await user_repo.get_by_telegram_id(telegram_id)
    if user:
        await callback.message.edit_reply_markup(  # type: ignore[union-attr]
            reply_markup=user_actions_keyboard(telegram_id, user.is_blocked)
        )
