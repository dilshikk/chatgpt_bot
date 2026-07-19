from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum


class PaymentStatus(StrEnum):
    PENDING   = "pending"
    PAID      = "paid"
    CANCELLED = "cancelled"
    FAILED    = "failed"


@dataclass(frozen=True, slots=True)
class PaymentResult:
    success:      bool
    external_id:  str | None
    status:       PaymentStatus
    amount_uzs:   int
    error:        str | None = None
    raw:          dict | None = None


class BasePaymentProvider(ABC):
    provider_name: str

    @abstractmethod
    async def create_payment(
        self,
        order_id: str,
        amount_uzs: int,
        description: str,
        return_url: str | None = None,
    ) -> str:
        """Создаёт платёж и возвращает URL для оплаты."""
        ...

    @abstractmethod
    async def check_payment(self, order_id: str) -> PaymentResult:
        """Проверяет статус платежа."""
        ...

    @abstractmethod
    async def handle_webhook(self, body: bytes, headers: dict) -> dict:
        """Обрабатывает входящий webhook от провайдера."""
        ...
