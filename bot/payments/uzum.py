from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

import aiohttp
from loguru import logger

from config.settings import settings
from payments.base import BasePaymentProvider, PaymentResult, PaymentStatus


class UzumProvider(BasePaymentProvider):
    """
    Uzum Bank (uzumbank.uz)
    Документация: https://developer.uzumbank.uz/
    """
    provider_name = "uzum"

    BASE_URL = "https://pay.uzumbank.uz"
    API_URL  = "https://api.uzumbank.uz/open-api"

    def __init__(self) -> None:
        self.merchant_id = settings.uzum_merchant_id
        self.secret_key  = settings.uzum_secret_key
        self.terminal_id = settings.uzum_terminal_id

    async def create_payment(
        self,
        order_id: str,
        amount_uzs: int,
        description: str,
        return_url: str | None = None,
    ) -> str:
        """Создаёт платёж через Uzum Bank API и возвращает ссылку."""
        payload = {
            "merchantId":  self.merchant_id,
            "terminalId":  self.terminal_id,
            "amount":      amount_uzs,
            "orderId":     order_id,
            "description": description,
            "currency":    "860",    # UZS ISO 4217
            "lang":        "ru",
        }
        if return_url:
            payload["returnUrl"] = return_url

        headers = {
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {self._generate_token(payload)}",
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.API_URL}/payment/create",
                    json=payload,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    data = await resp.json()
        except Exception as e:
            logger.error(f"Uzum create_payment error: {e}")
            raise

        if data.get("resultCode") != "0":
            raise RuntimeError(f"Uzum error: {data.get('resultMessage')}")

        pay_url = data.get("paymentUrl") or f"{self.BASE_URL}/pay/{order_id}"
        logger.info(f"Uzum payment created | order_id={order_id}")
        return pay_url

    async def check_payment(self, order_id: str) -> PaymentResult:
        headers = {"Authorization": f"Bearer {self._generate_token({'orderId': order_id})}"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.API_URL}/payment/status/{order_id}",
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    data = await resp.json()
        except Exception as e:
            return PaymentResult(False, order_id, PaymentStatus.FAILED, 0, str(e))

        status_map = {
            "PAID":      PaymentStatus.PAID,
            "CANCELLED": PaymentStatus.CANCELLED,
            "FAILED":    PaymentStatus.FAILED,
        }
        status_str = data.get("status", "PENDING")
        status = status_map.get(status_str, PaymentStatus.PENDING)
        success = status == PaymentStatus.PAID

        return PaymentResult(success, order_id, status, data.get("amount", 0), raw=data)

    async def handle_webhook(self, body: bytes, headers: dict) -> dict:
        """Верифицирует и обрабатывает уведомление от Uzum."""
        signature = headers.get("X-Signature", "")
        expected  = hmac.new(
            self.secret_key.encode(),
            body,
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(signature, expected):
            logger.warning("Uzum webhook: invalid signature")
            return {"status": "error", "message": "Invalid signature"}

        data = json.loads(body)
        logger.info(f"Uzum webhook | status={data.get('status')} | order={data.get('orderId')}")
        return {"status": "ok"}

    def _generate_token(self, payload: dict) -> str:
        """Простой HMAC-токен для API запросов."""
        data = json.dumps(payload, sort_keys=True)
        return hmac.new(
            self.secret_key.encode(), data.encode(), hashlib.sha256
        ).hexdigest()


uzum = UzumProvider()
