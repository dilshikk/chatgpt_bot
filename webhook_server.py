"""
Отдельный HTTP-сервер для приёма webhook от платёжных систем.
Запускается параллельно с ботом.
"""
from __future__ import annotations

import asyncio
import json

from aiohttp import web
from loguru import logger

from payments import get_provider
from database.connection import get_pool
from database.repositories.subscription import SubscriptionRepository


async def handle_webhook(request: web.Request) -> web.Response:
    """Универсальный обработчик webhook для всех провайдеров."""
    provider_name = request.match_info.get("provider", "")

    try:
        provider = get_provider(provider_name)
    except ValueError:
        return web.json_response({"error": "Unknown provider"}, status=404)

    body    = await request.read()
    headers = dict(request.headers)

    try:
        result = await provider.handle_webhook(body, headers)
    except Exception as e:
        logger.exception(f"Webhook handler error | provider={provider_name}")
        return web.json_response({"error": str(e)}, status=500)

    # Обрабатываем успешный платёж из webhook
    await _process_webhook_payment(provider_name, body, result)

    return web.json_response(result)


async def _process_webhook_payment(
    provider_name: str,
    body: bytes,
    result: dict,
) -> None:
    """Обрабатывает успешный платёж из webhook и активирует подписку."""
    try:
        data = json.loads(body)
    except Exception:
        return

    # Универсальное извлечение order_id по провайдеру
    order_id_keys = {
        "payme": lambda d: d.get("params", {}).get("account", {}).get("order_id"),
        "click": lambda d: d.get("merchant_trans_id"),
        "uzum":  lambda d: d.get("orderId"),
        "alif":  lambda d: d.get("order_id"),
    }
    get_order_id = order_id_keys.get(provider_name, lambda _: None)
    order_id = get_order_id(data)

    if not order_id or not order_id.startswith("sub_"):
        return

    # Извлекаем txn_id из order_id формата "sub_{txn_id}_{user_id}"
    parts = order_id.split("_")
    if len(parts) < 3:
        return
    txn_id = int(parts[1])

    pool = get_pool()
    sub_repo = SubscriptionRepository(pool)
    txn = await sub_repo._fetchrow(
        "SELECT * FROM transactions WHERE id=$1 AND status='pending'", txn_id
    )
    if not txn:
        return  # уже обработана или не найдена

    await sub_repo.mark_transaction_paid(txn_id, order_id, data)
    subscription = await sub_repo.create_subscription(
        user_id=txn["user_id"],
        plan_id=txn["plan_id"],
        duration_days=(await sub_repo.get_plan(txn["plan_id"])).duration_days,
    )
    await sub_repo._execute(
        "UPDATE transactions SET subscription_id=$2 WHERE id=$1",
        txn_id, subscription.id,
    )

    logger.info(
        f"Webhook payment activated | provider={provider_name} | "
        f"txn_id={txn_id} | sub_id={subscription.id}"
    )


async def create_webhook_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/webhook/{provider}", handle_webhook)
    app.router.add_get("/health", lambda _: web.json_response({"status": "ok"}))
    return app


async def start_webhook_server(host: str = "0.0.0.0", port: int = 8080) -> None:
    app = await create_webhook_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    logger.info(f"Webhook server started | http://{host}:{port}/webhook/{{provider}}")
