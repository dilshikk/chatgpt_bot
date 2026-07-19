from __future__ import annotations

import hashlib
import hmac
import json
import time

import aiohttp
from loguru import logger

from config.settings import settings
from payments.base import BasePaymentProvider, PaymentResult, PaymentStatus


class AlifProvider(BasePaymentProvider):
    """
    Alif Mobi / Alif Pay (alif.mobi)
    Документация: https://docs.alif.tj/ (UZ market)
    """
    provider_name = "alif"

    API_URL = "https://alifpay.uz/gate/pay"

    def __init__(self) -> None:
        self.merchant_id = settings.alif_merchant_id
        self.secret_key  = settings.alif_secret_key

    async def create_payment(
        self,
        order_id: str,
        amount_uzs: int,
        description: str,
        return_url: str | None = None,
    ) -> str:
        """Создаёт платёж через Alif."""
        amount_sum = amount_uzs // 100   # Alif принимает в сумах

        payload: dict[str, str | int] = {
            "merchant_id": self.merchant_id,
            "order_id":    order_id,
            "amount":      amount_sum,
            "description": description,
            "currency":    "UZS",
        }
        if return_url:
            payload["return_url"] = return_url

        payload["sign"] = self._sign(order_id, amount_sum)

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.API_URL}/create",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    data = await resp.json()
        except Exception as e:
            logger.error(f"Alif create error: {e}")
            raise

        pay_url = data.get("url") or data.get("redirect_url", "")
        if not pay_url:
            raise RuntimeError(f"Alif no payment URL: {data}")

        logger.info(f"Alif payment created | order_id={order_id}")
        return pay_url

    async def check_payment(self, order_id: str) -> PaymentResult:
        sign = self._sign(order_id, 0)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.API_URL}/status",
                    params={"merchant_id": self.merchant_id, "order_id": order_id, "sign": sign},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    data = await resp.json()
        except Exception as e:
            return PaymentResult(False, order_id, PaymentStatus.FAILED, 0, str(e))

        status_map = {"success": PaymentStatus.PAID, "cancelled": PaymentStatus.CANCELLED}
        status = status_map.get(data.get("status", ""), PaymentStatus.PENDING)
        return PaymentResult(status == PaymentStatus.PAID, order_id, status, 0, raw=data)

    async def handle_webhook(self, body: bytes, headers: dict) -> dict:
        data = json.loads(body)
        order_id   = data.get("order_id", "")
        amount_sum = int(data.get("amount", 0))
        received_sign = data.get("sign", "")

        expected = self._sign(order_id, amount_sum)
        if received_sign != expected:
            logger.warning(f"Alif webhook: invalid sign | order={order_id}")
            return {"status": "error"}

        logger.info(f"Alif webhook | status={data.get('status')} | order={order_id}")
        return {"status": "ok"}

    def _sign(self, order_id: str, amount: int) -> str:
        raw = f"{self.merchant_id}{order_id}{amount}{self.secret_key}"
        return hashlib.md5(raw.encode()).hexdigest()


alif = AlifProvider()
