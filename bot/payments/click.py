from __future__ import annotations

import hashlib
import json
import time

import aiohttp
from loguru import logger

from config.settings import settings
from payments.base import BasePaymentProvider, PaymentResult, PaymentStatus


class ClickProvider(BasePaymentProvider):
    """
    Click Up (click.uz)
    Документация: https://docs.click.uz/
    """
    provider_name = "click"

    CHECKOUT_URL = "https://my.click.uz/services/pay"
    API_URL      = "https://api.click.uz/v2/merchant"

    def __init__(self) -> None:
        self.merchant_id      = settings.click_merchant_id
        self.service_id       = settings.click_service_id
        self.secret_key       = settings.click_secret_key
        self.merchant_user_id = settings.click_merchant_user_id

    async def create_payment(
        self,
        order_id: str,
        amount_uzs: int,
        description: str,
        return_url: str | None = None,
    ) -> str:
        """
        Генерирует URL для оплаты через Click.
        amount_uzs — в тийинах, Click принимает в сумах → делим на 100.
        """
        amount_sum = amount_uzs // 100  # Click работает в сумах

        params = (
            f"?service_id={self.service_id}"
            f"&merchant_id={self.merchant_id}"
            f"&amount={amount_sum}"
            f"&transaction_param={order_id}"
            f"&merchant_user_id={self.merchant_user_id}"
        )
        if return_url:
            import urllib.parse
            params += f"&return_url={urllib.parse.quote(return_url)}"

        url = f"{self.CHECKOUT_URL}{params}"
        logger.info(f"Click payment URL | order_id={order_id} | amount={amount_sum} UZS")
        return url

    async def check_payment(self, order_id: str) -> PaymentResult:
        """Проверяет статус транзакции через Click API."""
        timestamp = str(int(time.time()))
        digest = hashlib.sha1(
            f"{timestamp}{self.secret_key}".encode()
        ).hexdigest()

        headers = {
            "Auth":         f"{self.merchant_user_id}:{digest}:{timestamp}",
            "Accept":       "application/json",
            "Content-Type": "application/json",
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.API_URL}/payment/status/{self.service_id}/{order_id}",
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    data = await resp.json()
        except Exception as e:
            logger.error(f"Click check error: {e}")
            return PaymentResult(False, order_id, PaymentStatus.FAILED, 0, str(e))

        # error_code 0 = успех
        if data.get("error") == 0:
            return PaymentResult(True, order_id, PaymentStatus.PAID, 0, raw=data)
        return PaymentResult(False, order_id, PaymentStatus.PENDING, 0, raw=data)

    async def handle_webhook(self, body: bytes, headers: dict) -> dict:
        """
        Click отправляет POST с параметрами оплаты.
        Два этапа: prepare (action=0) и complete (action=1).
        """
        try:
            params = json.loads(body) if body.startswith(b"{") else dict(
                pair.split("=") for pair in body.decode().split("&") if "=" in pair
            )
        except Exception as e:
            logger.error(f"Click webhook parse error: {e}")
            return {"error": -8, "error_note": "Invalid request"}

        action           = int(params.get("action", -1))
        click_trans_id   = params.get("click_trans_id", "")
        merchant_trans_id = params.get("merchant_trans_id", "")
        amount           = params.get("amount", "0")
        sign_time        = params.get("sign_time", "")
        sign_string      = params.get("sign_string", "")

        # Проверяем подпись
        expected_sign = hashlib.md5(
            f"{click_trans_id}{self.service_id}{self.secret_key}"
            f"{merchant_trans_id}{amount}{action}{sign_time}".encode()
        ).hexdigest()

        if sign_string != expected_sign:
            logger.warning(f"Click webhook: invalid sign | order={merchant_trans_id}")
            return {"error": -1, "error_note": "SIGN CHECK FAILED!"}

        if action == 0:
            # Prepare — просто подтверждаем что заказ существует
            logger.info(f"Click PREPARE | order={merchant_trans_id}")
            return {
                "click_trans_id":   click_trans_id,
                "merchant_trans_id": merchant_trans_id,
                "merchant_prepare_id": int(time.time()),
                "error":            0,
                "error_note":       "Success",
            }

        if action == 1:
            # Complete — платёж проведён
            logger.info(f"Click COMPLETE | order={merchant_trans_id}")
            return {
                "click_trans_id":    click_trans_id,
                "merchant_trans_id": merchant_trans_id,
                "merchant_confirm_id": int(time.time()),
                "error":             0,
                "error_note":        "Success",
            }

        return {"error": -8, "error_note": "Invalid action"}


click = ClickProvider()
