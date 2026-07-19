from __future__ import annotations

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, Message,
    InlineKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from loguru import logger

from bot.filters.private import IsPrivateChat
from cache import get_redis, K
from database import get_user_repo
from database.repositories.subscription import (
    SubscriptionRepository, Plan
)
from payments import get_provider, PROVIDERS
from config.settings import settings

router = Router()
router.message.filter(IsPrivateChat())


class PaymentStates(StatesGroup):
    choosing_plan     = State()
    choosing_provider = State()
    waiting_payment   = State()


# ─── Клавиатуры ──────────────────────────────────────────────────────────────

def plans_keyboard(plans: list[Plan]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for plan in plans:
        if plan.slug == "free":
            continue
        label = f"{plan.name} — {plan.price_formatted} / {plan.duration_days} дней"
        builder.button(text=label, callback_data=f"sub:plan:{plan.id}")
    builder.button(text="❌ Отмена", callback_data="sub:cancel")
    builder.adjust(1)
    return builder.as_markup()


def providers_keyboard(plan_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    provider_labels = {
        "payme": "💳 Payme",
        "click": "🟢 Click",
        "uzum":  "🔵 Uzum Bank",
        "alif":  "🟠 Alif",
    }
    for key, label in provider_labels.items():
        if key in PROVIDERS:
            builder.button(text=label, callback_data=f"sub:pay:{plan_id}:{key}")
    builder.button(text="◀️ Назад", callback_data="sub:back_plans")
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def check_payment_keyboard(plan_id: int, provider: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Я оплатил(а)",   callback_data=f"sub:check:{plan_id}:{provider}")
    builder.button(text="❌ Отмена",          callback_data="sub:cancel")
    builder.adjust(1)
    return builder.as_markup()


# ─── Хендлеры ────────────────────────────────────────────────────────────────

@router.message(Command("subscribe"))
async def cmd_subscribe(
    message: Message,
    sub_repo: SubscriptionRepository,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    user_repo = get_user_repo()
    user = await user_repo.get_by_telegram_id(tg_user.id)
    if not user:
        await message.answer("⚠️ Сначала запустите /start")
        return

    plans = await sub_repo.get_all_plans()
    active = await sub_repo.get_active_subscription(user.id)

    status_text = ""
    if active:
        active_plan = await sub_repo.get_plan(active.plan_id)
        plan_name = active_plan.name if active_plan else "Unknown"
        expires = active.expires_at.strftime("%d.%m.%Y")
        status_text = (
            f"✅ Текущая подписка: <b>{plan_name}</b>\n"
            f"⏳ Действует до: <b>{expires}</b>\n\n"
        )

    plans_text = "\n".join(
        f"• <b>{p.name}</b> — {p.price_formatted}/мес\n"
        f"  {p.daily_messages} сообщ/день · {p.daily_tokens:,} токенов/день\n"
        f"  Модели: {', '.join(p.allowed_models)}"
        for p in plans if p.slug != "free"
    )

    await message.answer(
        f"💎 <b>Подписки</b>\n\n"
        f"{status_text}"
        f"{plans_text}\n\n"
        f"Выберите тариф:",
        reply_markup=plans_keyboard(plans),
    )


@router.callback_query(F.data.startswith("sub:plan:"))
async def cb_plan_selected(
    callback: CallbackQuery,
    state: FSMContext,
    sub_repo: SubscriptionRepository,
) -> None:
    plan_id = int(callback.data.split(":")[-1])  # type: ignore[union-attr]
    plan = await sub_repo.get_plan(plan_id)
    if not plan:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    await state.update_data(selected_plan_id=plan_id)
    await state.set_state(PaymentStates.choosing_provider)

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"💎 Тариф: <b>{plan.name}</b>\n"
        f"💰 Сумма: <b>{plan.price_formatted}</b>\n"
        f"📅 Срок: <b>{plan.duration_days} дней</b>\n\n"
        f"Выберите способ оплаты:",
        reply_markup=providers_keyboard(plan_id),
    )
    await callback.answer()


@router.callback_query(F.data == "sub:back_plans")
async def cb_back_plans(
    callback: CallbackQuery,
    state: FSMContext,
    sub_repo: SubscriptionRepository,
) -> None:
    await state.clear()
    plans = await sub_repo.get_all_plans()
    await callback.message.edit_text(  # type: ignore[union-attr]
        "💎 <b>Выберите тариф:</b>",
        reply_markup=plans_keyboard(plans),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sub:pay:"))
async def cb_provider_selected(
    callback: CallbackQuery,
    state: FSMContext,
    sub_repo: SubscriptionRepository,
) -> None:
    _, _, plan_id_str, provider_name = callback.data.split(":")  # type: ignore[union-attr]
    plan_id = int(plan_id_str)

    plan = await sub_repo.get_plan(plan_id)
    if not plan:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    tg_user = callback.from_user
    user_repo = get_user_repo()
    user = await user_repo.get_by_telegram_id(tg_user.id)
    if not user:
        await callback.answer()
        return

    # Создаём транзакцию в БД
    txn = await sub_repo.create_transaction(
        user_id=user.id,
        plan_id=plan_id,
        provider=provider_name,
        amount_uzs=plan.price_uzs,
    )

    # Генерируем order_id
    order_id = f"sub_{txn.id}_{tg_user.id}"

    # Создаём платёж у провайдера
    provider = get_provider(provider_name)
    return_url = f"https://t.me/{(await callback.bot.get_me()).username}"  # type: ignore[union-attr]

    try:
        pay_url = await provider.create_payment(
            order_id=order_id,
            amount_uzs=plan.price_uzs,
            description=f"Подписка {plan.name} — ChatGPT Bot",
            return_url=return_url,
        )
    except Exception as e:
        logger.exception(f"Payment creation error | provider={provider_name} | user={tg_user.id}")
        await callback.message.edit_text(  # type: ignore[union-attr]
            f"❌ Ошибка создания платежа: {e}\n\nПопробуйте другой способ оплаты.",
            reply_markup=providers_keyboard(plan_id),
        )
        await callback.answer()
        return

    # Сохраняем order_id в транзакции
    await sub_repo._execute(
        "UPDATE transactions SET external_id=$2 WHERE id=$1",
        txn.id, order_id,
    )

    # Кешируем pending платёж в Redis (30 мин)
    redis = get_redis()
    await redis.setex(
        K.pending_payment(tg_user.id),
        1800,
        f"{txn.id}:{plan_id}:{provider_name}:{order_id}",
    )

    await state.set_state(PaymentStates.waiting_payment)

    provider_labels = {
        "payme": "Payme", "click": "Click",
        "uzum": "Uzum Bank", "alif": "Alif"
    }

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"💳 <b>Оплата через {provider_labels.get(provider_name, provider_name)}</b>\n\n"
        f"Тариф: <b>{plan.name}</b>\n"
        f"Сумма: <b>{plan.price_formatted}</b>\n\n"
        f"🔗 <a href='{pay_url}'>Перейти к оплате</a>\n\n"
        f"После оплаты нажмите кнопку ниже:",
        reply_markup=check_payment_keyboard(plan_id, provider_name),
        disable_web_page_preview=True,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sub:check:"))
async def cb_check_payment(
    callback: CallbackQuery,
    state: FSMContext,
    sub_repo: SubscriptionRepository,
) -> None:
    tg_user = callback.from_user
    await callback.answer("Проверяю платёж...")

    redis = get_redis()
    pending = await redis.get(K.pending_payment(tg_user.id))

    if not pending:
        await callback.message.edit_text(  # type: ignore[union-attr]
            "⚠️ Сессия оплаты истекла. Начните заново: /subscribe"
        )
        await state.clear()
        return

    txn_id_str, plan_id_str, provider_name, order_id = pending.split(":", 3)
    txn_id  = int(txn_id_str)
    plan_id = int(plan_id_str)

    provider = get_provider(provider_name)

    try:
        result = await provider.check_payment(order_id)
    except Exception as e:
        logger.exception(f"Payment check error | user={tg_user.id}")
        await callback.message.edit_text(  # type: ignore[union-attr]
            f"❌ Ошибка проверки: {e}\n\nПопробуйте позже."
        )
        return

    if result.success:
        await _activate_subscription(
            callback=callback,
            tg_user_id=tg_user.id,
            txn_id=txn_id,
            plan_id=plan_id,
            provider_name=provider_name,
            order_id=order_id,
            sub_repo=sub_repo,
            state=state,
        )
    else:
        _, _, plan_id_s, prov = callback.data.split(":")  # type: ignore[union-attr]
        await callback.message.edit_text(  # type: ignore[union-attr]
            f"⏳ Платёж ещё не поступил.\n\n"
            f"Статус: <b>{result.status}</b>\n\n"
            f"Оплатите и нажмите кнопку снова.",
            reply_markup=check_payment_keyboard(int(plan_id_s), prov),
        )


async def _activate_subscription(
    callback: CallbackQuery,
    tg_user_id: int,
    txn_id: int,
    plan_id: int,
    provider_name: str,
    order_id: str,
    sub_repo: SubscriptionRepository,
    state: FSMContext,
) -> None:
    """Активирует подписку после успешной оплаты."""
    user_repo = get_user_repo()
    user = await user_repo.get_by_telegram_id(tg_user_id)
    if not user:
        return

    plan = await sub_repo.get_plan(plan_id)
    if not plan:
        return

    # Обновляем транзакцию
    await sub_repo.mark_transaction_paid(txn_id, order_id, {"provider": provider_name})

    # Создаём подписку
    subscription = await sub_repo.create_subscription(
        user_id=user.id,
        plan_id=plan_id,
        duration_days=plan.duration_days,
    )

    # Привязываем подписку к транзакции
    await sub_repo._execute(
        "UPDATE transactions SET subscription_id=$2 WHERE id=$1",
        txn_id, subscription.id,
    )

    # Сбрасываем кеш подписки в Redis
    redis = get_redis()
    await redis.delete(K.user_subscription(user.id))
    await redis.delete(K.pending_payment(tg_user_id))

    await state.clear()

    logger.info(
        f"Subscription activated | user_id={user.id} | "
        f"plan={plan.slug} | provider={provider_name}"
    )

    await callback.message.edit_text(  # type: ignore[union-attr]
        f"✅ <b>Подписка активирована!</b>\n\n"
        f"🎉 Тариф: <b>{plan.name}</b>\n"
        f"📅 Действует до: <b>{subscription.expires_at.strftime('%d.%m.%Y')}</b>\n\n"
        f"Теперь вам доступно:\n"
        f"• {plan.daily_messages} сообщений/день\n"
        f"• {plan.daily_tokens:,} токенов/день\n"
        f"• Модели: {', '.join(plan.allowed_models)}\n\n"
        f"Приятного использования! 🚀"
    )


@router.callback_query(F.data == "sub:cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    redis = get_redis()
    await redis.delete(K.pending_payment(callback.from_user.id))
    await callback.message.edit_text("❌ Оформление подписки отменено.")  # type: ignore[union-attr]
    await callback.answer()
