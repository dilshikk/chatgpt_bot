from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

import aiohttp
from loguru import logger

from config.settings import settings
from payments.base import BasePaymentProvider, PaymentResult, PaymentStatus


class PaymeProvider(BasePaymentProvider):
    """
    Payme Business (payme.uz)
    Документация: https://developer.help.payme.uz/
    """
    provider_name = "payme"

    BASE_URL = "https://checkout.paycom.uz"
    API_URL  = "https://checkout.paycom.uz/api"   # для merchant API

    def __init__(self) -> None:
        self.merchant_id  = settings.payme_merchant_id
        self.secret_key   = settings.payme_secret_key
        self.test_mode    = settings.payme_test_mode

        if self.test_mode:
            self.BASE_URL = "https://test.paycom.uz"
            self.API_URL  = "https://test.paycom.uz/api"

    async def create_payment(
        self,
        order_id: str,
        amount_uzs: int,
        description: str,
        return_url: str | None = None,
    ) -> str:
        """
        Возвращает URL для оплаты через Payme.
        amount_uzs — сумма в тийинах (1 сум = 100 тийинов).
        """
        params = {
            "m": self.merchant_id,
            "ac.order_id": order_id,
            "a":  amount_uzs,   # тийины
            "l":  "ru",
        }
        if return_url:
            params["c"] = return_url

        # Кодируем параметры в base64
        params_str = json.dumps(params, separators=(",", ":"))
        encoded    = base64.b64encode(params_str.encode()).decode()
        url = f"{self.BASE_URL}/{encoded}"

        logger.info(f"Payme payment URL created | order_id={order_id} | amount={amount_uzs}")
        return url

    async def check_payment(self, order_id: str) -> PaymentResult:
        """Проверяет статус через Payme Merchant API."""
        payload = {
            "id":     1,
            "method": "CheckTransaction",
            "params": {"id": order_id},
        }
        headers = self._auth_headers()

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.API_URL, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=10)
                ) as resp:
                    data = await resp.json()
        except Exception as e:
            logger.error(f"Payme check_payment error: {e}")
            return PaymentResult(False, order_id, PaymentStatus.FAILED, 0, str(e))

        result = data.get("result", {})
        state  = result.get("state", 0)

        # Payme states: 1=создана, 2=оплачена, -1=отменена, -2=отменена после оплаты
        if state == 2:
            return PaymentResult(True, order_id, PaymentStatus.PAID, result.get("amount", 0), raw=data)
        if state in (-1, -2):
            return PaymentResult(False, order_id, PaymentStatus.CANCELLED, 0, raw=data)
        return PaymentResult(False, order_id, PaymentStatus.PENDING, 0, raw=data)

    async def handle_webhook(self, body: bytes, headers: dict) -> dict:
        """
        Обрабатывает JSON-RPC запросы от Payme.
        Проверяет Basic Auth заголовок.
        """
        # Проверяем авторизацию
        auth = headers.get("Authorization", "")
        expected = base64.b64encode(
            f"Paycom:{self.secret_key}".encode()
        ).decode()
        if auth != f"Basic {expected}":
            logger.warning("Payme webhook: invalid authorization")
            return {"error": {"code": -32504, "message": "Forbidden"}}

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return {"error": {"code": -32700, "message": "Parse error"}}

        method = data.get("method", "")
        params = data.get("params", {})
        req_id = data.get("id", 1)

        logger.info(f"Payme webhook | method={method}")

        handler = {
            "CheckPerformTransaction": self._check_perform,
            "CreateTransaction":       self._create_transaction,
            "PerformTransaction":      self._perform_transaction,
            "CancelTransaction":       self._cancel_transaction,
            "CheckTransaction":        self._check_transaction_status,
            "GetStatement":            self._get_statement,
        }.get(method)

        if not handler:
            return {"id": req_id, "error": {"code": -32601, "message": "Method not found"}}

        result = await handler(params)
        return {"id": req_id, "result": result}

    # ─── Внутренние методы Payme ─────────────────────────────────────

    async def _check_perform(self, params: dict) -> dict:
        order_id = params.get("account", {}).get("order_id")
        if not order_id:
            return {"error": {"code": -31050, "message": {"ru": "Заказ не найден"}}}
        return {"allow": True}

    async def _create_transaction(self, params: dict) -> dict:
        from database import get_message_repo   # избегаем circular import
        import time
        return {
            "create_time": int(time.time() * 1000),
            "transaction":  params.get("id"),
            "state":        1,
        }

    async def _perform_transaction(self, params: dict) -> dict:
        import time
        return {
            "transaction":  params.get("id"),
            "perform_time": int(time.time() * 1000),
            "state":        2,
        }

    async def _cancel_transaction(self, params: dict) -> dict:
        import time
        return {
            "transaction": params.get("id"),
            "cancel_time": int(time.time() * 1000),
            "state":      -1,
        }

    async def _check_transaction_status(self, params: dict) -> dict:
        import time
        return {
            "create_time":  int(time.time() * 1000),
            "perform_time": 0,
            "cancel_time":  0,
            "transaction":  params.get("id"),
            "state":        1,
            "reason":       None,
        }

    async def _get_statement(self, params: dict) -> dict:
        return {"transactions": []}

    def _auth_headers(self) -> dict[str, str]:
        token = base64.b64encode(
            f"{self.merchant_id}:{self.secret_key}".encode()
        ).decode()
        return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


payme = PaymeProvider()
