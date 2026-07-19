from __future__ import annotations

import json
from asyncpg import Pool
from loguru import logger

from database.models import Broadcast   # переиспользуем base
from database.repositories.base import BaseRepository


class Plan:
    __slots__ = (
        "id", "slug", "name", "price_uzs", "duration_days",
        "daily_messages", "daily_tokens", "allowed_models",
        "max_file_size_mb", "is_active", "sort_order",
    )

    def __init__(self, record) -> None:
        self.id             = record["id"]
        self.slug           = record["slug"]
        self.name           = record["name"]
        self.price_uzs      = record["price_uzs"]
        self.duration_days  = record["duration_days"]
        self.daily_messages = record["daily_messages"]
        self.daily_tokens   = record["daily_tokens"]
        self.allowed_models = list(record["allowed_models"])
        self.max_file_size_mb = record["max_file_size_mb"]
        self.is_active      = record["is_active"]
        self.sort_order     = record["sort_order"]

    @property
    def price_sum(self) -> int:
        return self.price_uzs // 100

    @property
    def price_formatted(self) -> str:
        return f"{self.price_sum:,} сум".replace(",", " ")


class Subscription:
    __slots__ = (
        "id", "user_id", "plan_id", "status",
        "started_at", "expires_at", "auto_renew", "created_at",
    )

    def __init__(self, record) -> None:
        self.id         = record["id"]
        self.user_id    = record["user_id"]
        self.plan_id    = record["plan_id"]
        self.status     = record["status"]
        self.started_at = record["started_at"]
        self.expires_at = record["expires_at"]
        self.auto_renew = record["auto_renew"]
        self.created_at = record["created_at"]


class Transaction:
    __slots__ = (
        "id", "user_id", "plan_id", "subscription_id",
        "provider", "external_id", "amount_uzs",
        "status", "provider_data", "created_at", "updated_at", "paid_at",
    )

    def __init__(self, record) -> None:
        for field in self.__slots__:
            setattr(self, field, record[field])


class SubscriptionRepository(BaseRepository):
    def __init__(self, pool: Pool) -> None:
        super().__init__(pool)

    # ─── Plans ───────────────────────────────────────────────────────

    async def get_all_plans(self, active_only: bool = True) -> list[Plan]:
        where = "WHERE is_active = TRUE" if active_only else ""
        records = await self._fetch(
            f"SELECT * FROM plans {where} ORDER BY sort_order"
        )
        return [Plan(r) for r in records]

    async def get_plan(self, plan_id: int) -> Plan | None:
        r = await self._fetchrow("SELECT * FROM plans WHERE id=$1", plan_id)
        return Plan(r) if r else None

    async def get_plan_by_slug(self, slug: str) -> Plan | None:
        r = await self._fetchrow("SELECT * FROM plans WHERE slug=$1", slug)
        return Plan(r) if r else None

    # ─── Subscriptions ───────────────────────────────────────────────

    async def get_active_subscription(self, user_id: int) -> Subscription | None:
        r = await self._fetchrow(
            """
            SELECT s.* FROM subscriptions s
            WHERE s.user_id=$1
              AND s.status='active'
              AND s.expires_at > NOW()
            ORDER BY s.expires_at DESC
            LIMIT 1
            """,
            user_id,
        )
        return Subscription(r) if r else None

    async def create_subscription(
        self, user_id: int, plan_id: int, duration_days: int
    ) -> Subscription:
        r = await self._fetchrow(
            """
            INSERT INTO subscriptions (user_id, plan_id, status, expires_at)
            VALUES ($1, $2, 'active', NOW() + ($3 || ' days')::INTERVAL)
            RETURNING *
            """,
            user_id, plan_id, str(duration_days),
        )
        logger.info(f"Subscription created | user_id={user_id} | plan_id={plan_id}")
        return Subscription(r)

    async def expire_old_subscriptions(self) -> int:
        """Помечает просроченные подписки. Вызывается из cron."""
        result = await self._execute(
            """
            UPDATE subscriptions
            SET status='expired'
            WHERE status='active' AND expires_at <= NOW()
            """
        )
        count = int(result.split()[-1]) if result else 0
        if count:
            logger.info(f"Expired {count} subscriptions")
        return count

    # ─── Transactions ─────────────────────────────────────────────────

    async def create_transaction(
        self,
        user_id: int,
        plan_id: int,
        provider: str,
        amount_uzs: int,
        external_id: str | None = None,
    ) -> Transaction:
        r = await self._fetchrow(
            """
            INSERT INTO transactions
                (user_id, plan_id, provider, amount_uzs, external_id)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
            """,
            user_id, plan_id, provider, amount_uzs, external_id,
        )
        return Transaction(r)

    async def mark_transaction_paid(
        self,
        transaction_id: int,
        external_id: str,
        provider_data: dict,
    ) -> Transaction | None:
        r = await self._fetchrow(
            """
            UPDATE transactions
            SET status='paid', external_id=$2,
                provider_data=$3::jsonb, paid_at=NOW()
            WHERE id=$1
            RETURNING *
            """,
            transaction_id, external_id, json.dumps(provider_data),
        )
        return Transaction(r) if r else None

    async def mark_transaction_failed(
        self, transaction_id: int, reason: str
    ) -> None:
        await self._execute(
            "UPDATE transactions SET status='failed', provider_data=$2::jsonb WHERE id=$1",
            transaction_id, json.dumps({"reason": reason}),
        )

    async def get_transaction_by_external(
        self, provider: str, external_id: str
    ) -> Transaction | None:
        r = await self._fetchrow(
            "SELECT * FROM transactions WHERE provider=$1 AND external_id=$2",
            provider, external_id,
        )
        return Transaction(r) if r else None

    async def get_user_transactions(
        self, user_id: int, limit: int = 10
    ) -> list[Transaction]:
        records = await self._fetch(
            "SELECT * FROM transactions WHERE user_id=$1 ORDER BY created_at DESC LIMIT $2",
            user_id, limit,
        )
        return [Transaction(r) for r in records]

    async def get_pending_transaction(self, user_id: int) -> Transaction | None:
        r = await self._fetchrow(
            """
            SELECT * FROM transactions
            WHERE user_id=$1 AND status='pending'
            ORDER BY created_at DESC LIMIT 1
            """,
            user_id,
        )
        return Transaction(r) if r else None
