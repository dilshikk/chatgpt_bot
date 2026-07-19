from __future__ import annotations

from asyncpg import Pool
from database.models import GlobalStats, Broadcast
from database.repositories.base import BaseRepository


class StatsRepository(BaseRepository):
    def __init__(self, pool: Pool) -> None:
        super().__init__(pool)

    async def get_global_stats(self) -> GlobalStats:
        """Собирает всю статистику одним запросом через CTE."""
        record = await self._fetchrow("""
            WITH
            user_stats AS (
                SELECT
                    COUNT(*)                                                  AS total_users,
                    COUNT(*) FILTER (WHERE is_blocked)                        AS blocked_users,
                    COUNT(*) FILTER (WHERE last_active_at >= NOW() - INTERVAL '24 hours') AS active_today,
                    COUNT(*) FILTER (WHERE last_active_at >= NOW() - INTERVAL '7 days')  AS active_week,
                    COUNT(*) FILTER (WHERE created_at    >= NOW() - INTERVAL '24 hours') AS new_today,
                    COUNT(*) FILTER (WHERE created_at    >= NOW() - INTERVAL '7 days')   AS new_week
                FROM users
            ),
            msg_stats AS (
                SELECT
                    COUNT(*)                                                    AS total_messages,
                    COUNT(*)    FILTER (WHERE created_at >= NOW() - INTERVAL '24 hours') AS messages_today,
                    COALESCE(SUM(tokens_used), 0)                               AS total_tokens,
                    COALESCE(SUM(tokens_used) FILTER (
                        WHERE created_at >= NOW() - INTERVAL '24 hours'), 0)    AS tokens_today
                FROM messages
                WHERE role = 'assistant'
            )
            SELECT
                u.total_users, u.blocked_users,
                u.active_today, u.active_week,
                u.new_today, u.new_week,
                m.total_messages, m.messages_today,
                m.total_tokens, m.tokens_today
            FROM user_stats u, msg_stats m
        """)

        return GlobalStats(
            total_users=record["total_users"] or 0,
            blocked_users=record["blocked_users"] or 0,
            active_today=record["active_today"] or 0,
            active_week=record["active_week"] or 0,
            new_today=record["new_today"] or 0,
            new_week=record["new_week"] or 0,
            total_messages=record["total_messages"] or 0,
            messages_today=record["messages_today"] or 0,
            total_tokens=int(record["total_tokens"] or 0),
            tokens_today=int(record["tokens_today"] or 0),
        )

    # ------------------------------------------------------------------
    # Broadcasts
    # ------------------------------------------------------------------

    async def create_broadcast(self, admin_id: int, text: str, total: int) -> Broadcast:
        record = await self._fetchrow(
            """
            INSERT INTO broadcasts (admin_id, text, total, status)
            VALUES ($1, $2, $3, 'running')
            RETURNING *
            """,
            admin_id, text, total,
        )
        return self._map_broadcast(record)

    async def update_broadcast_progress(
        self, broadcast_id: int, sent: int, failed: int
    ) -> None:
        await self._execute(
            "UPDATE broadcasts SET sent=$2, failed=$3 WHERE id=$1",
            broadcast_id, sent, failed,
        )

    async def finish_broadcast(
        self, broadcast_id: int, sent: int, failed: int, status: str = "done"
    ) -> None:
        await self._execute(
            """
            UPDATE broadcasts
            SET sent=$2, failed=$3, status=$4, finished_at=NOW()
            WHERE id=$1
            """,
            broadcast_id, sent, failed, status,
        )

    async def get_last_broadcasts(self, limit: int = 5) -> list[Broadcast]:
        records = await self._fetch(
            "SELECT * FROM broadcasts ORDER BY created_at DESC LIMIT $1",
            limit,
        )
        return [self._map_broadcast(r) for r in records]

    @staticmethod
    def _map_broadcast(record) -> Broadcast:
        return Broadcast(
            id=record["id"],
            admin_id=record["admin_id"],
            text=record["text"],
            total=record["total"],
            sent=record["sent"],
            failed=record["failed"],
            status=record["status"],
            created_at=record["created_at"],
            finished_at=record["finished_at"],
        )
