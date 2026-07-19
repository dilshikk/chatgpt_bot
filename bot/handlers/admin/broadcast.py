from __future__ import annotations

import asyncio

from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.filters.admin import IsAdmin
from bot.keyboards.admin import broadcast_confirm_keyboard, back_to_panel_keyboard
from database.repositories.user import UserRepository
from database.repositories.stats import StatsRepository
from loguru import logger

router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

# Интервал между сообщениями (сек) — защита от flood
SEND_DELAY = 0.05
# Как часто обновлять прогресс-сообщение
PROGRESS_STEP = 50


class BroadcastStates(StatesGroup):
    waiting_text = State()
    waiting_confirm = State()


@router.callback_query(lambda c: c.data == "adm:broadcast")
async def cb_broadcast_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BroadcastStates.waiting_text)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "📢 <b>Рассылка</b>\n\n"
        "Отправьте текст сообщения для рассылки.\n"
        "Поддерживается HTML-форматирование.\n\n"
        "<i>Для отмены — /cancel</i>",
        reply_markup=None,
    )
    await callback.answer()


@router.message(BroadcastStates.waiting_text)
async def handle_broadcast_text(
    message: Message,
    state: FSMContext,
    user_repo: UserRepository,
) -> None:
    total = await user_repo.count_total()
    text = message.text or message.caption or ""

    await state.update_data(broadcast_text=text)
    await state.set_state(BroadcastStates.waiting_confirm)

    await message.answer(
        f"📢 <b>Предпросмотр рассылки</b>\n\n"
        f"────────────────\n"
        f"{text}\n"
        f"────────────────\n\n"
        f"👥 Получателей: <b>{total:,}</b>\n\n"
        f"Подтвердить отправку?",
        reply_markup=broadcast_confirm_keyboard(),
    )


@router.callback_query(lambda c: c.data == "adm:broadcast:cancel")
async def cb_broadcast_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(  # type: ignore[union-attr]
        "❌ Рассылка отменена.",
        reply_markup=back_to_panel_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "adm:broadcast:confirm")
async def cb_broadcast_confirm(
    callback: CallbackQuery,
    state: FSMContext,
    bot: Bot,
    user_repo: UserRepository,
    stats_repo: StatsRepository,
) -> None:
    data = await state.get_data()
    text = data.get("broadcast_text", "")
    await state.clear()

    if not text:
        await callback.answer("Текст не найден", show_alert=True)
        return

    telegram_ids = await user_repo.get_all_active_ids()
    total = len(telegram_ids)

    broadcast = await stats_repo.create_broadcast(
        admin_id=callback.from_user.id,
        text=text,
        total=total,
    )

    # Стартовое сообщение с прогрессом
    progress_msg = await callback.message.edit_text(  # type: ignore[union-attr]
        _progress_text(broadcast.id, 0, 0, total),
        reply_markup=None,
    )
    await callback.answer()

    # Запускаем рассылку в фоне, не блокируя event loop
    asyncio.create_task(
        _run_broadcast(
            bot=bot,
            progress_msg=progress_msg,
            broadcast_id=broadcast.id,
            telegram_ids=telegram_ids,
            text=text,
            stats_repo=stats_repo,
        )
    )


async def _run_broadcast(
    bot: Bot,
    progress_msg: Message,
    broadcast_id: int,
    telegram_ids: list[int],
    text: str,
    stats_repo: StatsRepository,
) -> None:
    sent = 0
    failed = 0
    total = len(telegram_ids)

    for i, tg_id in enumerate(telegram_ids, start=1):
        try:
            await bot.send_message(tg_id, text, parse_mode="HTML")
            sent += 1
        except Exception as e:
            failed += 1
            logger.warning(f"Broadcast failed for {tg_id}: {e}")

        await asyncio.sleep(SEND_DELAY)

        # Обновляем прогресс каждые PROGRESS_STEP сообщений
        if i % PROGRESS_STEP == 0 or i == total:
            try:
                await progress_msg.edit_text(
                    _progress_text(broadcast_id, sent, failed, total)
                )
                await stats_repo.update_broadcast_progress(broadcast_id, sent, failed)
            except Exception:
                pass  # TooManyRequests и прочие — пропускаем

    await stats_repo.finish_broadcast(broadcast_id, sent, failed)

    try:
        await progress_msg.edit_text(
            f"✅ <b>Рассылка #{broadcast_id} завершена</b>\n\n"
            f"📤 Отправлено: <b>{sent:,}</b>\n"
            f"❌ Ошибок:     <b>{failed:,}</b>\n"
            f"📊 Итого:      <b>{total:,}</b>",
            reply_markup=back_to_panel_keyboard(),
        )
    except Exception:
        pass

    logger.info(
        f"Broadcast #{broadcast_id} done | "
        f"sent={sent} | failed={failed} | total={total}"
    )


def _progress_text(
    broadcast_id: int, sent: int, failed: int, total: int
) -> str:
    done = sent + failed
    pct = int(done / total * 100) if total else 0
    filled = pct // 10
    bar = "█" * filled + "░" * (10 - filled)

    return (
        f"📢 <b>Рассылка #{broadcast_id}</b>\n\n"
        f"[{bar}] {pct}%\n\n"
        f"📤 Отправлено: <b>{sent:,}</b>\n"
        f"❌ Ошибок:     <b>{failed:,}</b>\n"
        f"📊 Всего:      <b>{total:,}</b>"
    )
