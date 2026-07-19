from __future__ import annotations

from asyncpg import Pool
from loguru import logger

from database.models import Dialog, Message
from database.repositories.base import BaseRepository


class MessageRepository(BaseRepository):
    def __init__(self, pool: Pool) -> None:
        super().__init__(pool)

    # ------------------------------------------------------------------
    # Dialogs
    # ------------------------------------------------------------------

    async def get_active_dialog(self, user_id: int) -> Dialog | None:
        record = await self._fetchrow(
            """
            SELECT * FROM dialogs
            WHERE user_id = $1 AND is_active = TRUE
            ORDER BY created_at DESC
            LIMIT 1
            """,
            user_id,
        )
        return self._map_dialog(record) if record else None

    async def create_dialog(self, user_id: int) -> Dialog:
        record = await self._fetchrow(
            """
            INSERT INTO dialogs (user_id, is_active)
            VALUES ($1, TRUE)
            RETURNING *
            """,
            user_id,
        )
        dialog = self._map_dialog(record)
        logger.debug(f"New dialog created | dialog_id={dialog.id} | user_id={user_id}")
        return dialog

    async def close_active_dialogs(self, user_id: int) -> None:
        """Закрывает все активные диалоги пользователя."""
        await self._execute(
            """
            UPDATE dialogs
            SET is_active = FALSE, ended_at = NOW()
            WHERE user_id = $1 AND is_active = TRUE
            """,
            user_id,
        )

    async def get_or_create_active_dialog(self, user_id: int) -> Dialog:
        dialog = await self.get_active_dialog(user_id)
        if dialog:
            return dialog
        return await self.create_dialog(user_id)

    async def reset_dialog(self, user_id: int) -> Dialog:
        """Закрывает текущий диалог и создаёт новый."""
        await self.close_active_dialogs(user_id)
        return await self.create_dialog(user_id)

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    # Обновить метод add_message:

    async def add_message(
        self,
        dialog_id: int,
        user_id: int,
        role: str,
        content: str,
        tokens_used: int = 0,
        media_type: str = "text",
        media_file_id: str | None = None,
    ) -> Message:
        record = await self._fetchrow(
            """
            INSERT INTO messages
                (dialog_id, user_id, role, content, tokens_used, media_type, media_file_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING *
            """,
            dialog_id, user_id, role, content, tokens_used, media_type, media_file_id,
        )
        return self._map_message(record)


    async def get_dialog_history(
        self,
        dialog_id: int,
        limit: int = 20,
    ) -> list[Message]:
        """
        Возвращает последние `limit` сообщений диалога в хронологическом порядке.
        """
        records = await self._fetch(
            """
            SELECT * FROM (
                SELECT * FROM messages
                WHERE dialog_id = $1
                ORDER BY created_at DESC
                LIMIT $2
            ) sub
            ORDER BY created_at ASC
            """,
            dialog_id, limit,
        )
        return [self._map_message(r) for r in records]

    async def count_user_messages_today(self, user_id: int) -> int:
        """Считает сообщения пользователя за последние 24 часа."""
        return int(await self._fetchval(
            """
            SELECT COUNT(*) FROM messages
            WHERE user_id = $1
              AND role = 'user'
              AND created_at >= NOW() - INTERVAL '24 hours'
            """,
            user_id,
        ) or 0)

    async def count_user_tokens_today(self, user_id: int) -> int:
        """Считает токены пользователя за последние 24 часа."""
        return int(await self._fetchval(
            """
            SELECT COALESCE(SUM(tokens_used), 0) FROM messages
            WHERE user_id = $1
              AND created_at >= NOW() - INTERVAL '24 hours'
            """,
            user_id,
        ) or 0)

    # ------------------------------------------------------------------
    # Mappers
    # ------------------------------------------------------------------

    @staticmethod
    def _map_dialog(record) -> Dialog:
        return Dialog(
            id=record["id"],
            user_id=record["user_id"],
            is_active=record["is_active"],
            created_at=record["created_at"],
            ended_at=record["ended_at"],
        )

    @staticmethod
    def _map_message(record) -> Message:
        return Message(
            id=record["id"],
            dialog_id=record["dialog_id"],
            user_id=record["user_id"],
            role=record["role"],
            content=record["content"],
            tokens_used=record["tokens_used"] or 0,
            created_at=record["created_at"],
        )
