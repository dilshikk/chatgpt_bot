from __future__ import annotations

from payments.base import BasePaymentProvider, PaymentResult, PaymentStatus
from payments.payme import payme
from payments.click import click
from payments.uzum import uzum
from payments.alif import alif

PROVIDERS: dict[str, BasePaymentProvider] = {
    "payme": payme,
    "click": click,
    "uzum":  uzum,
    "alif":  alif,
}


def get_provider(name: str) -> BasePaymentProvider:
    provider = PROVIDERS.get(name)
    if not provider:
        raise ValueError(f"Unknown payment provider: {name}")
    return provider
