from __future__ import annotations

from asyncpg import Pool
from loguru import logger

from database.models import User
from database.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    def __init__(self, pool: Pool) -> None:
        super().__init__(pool)

    @staticmethod
    def _map(record) -> User:
        return User(
            id=record["id"],
            telegram_id=record["telegram_id"],
            username=record["username"],
            first_name=record["first_name"],
            last_name=record["last_name"],
            language_code=record["language_code"] or "ru",
            is_active=record["is_active"],
            is_blocked=record["is_blocked"],
            created_at=record["created_at"],
            updated_at=record["updated_at"],
        )

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        record = await self._fetchrow(
            "SELECT * FROM users WHERE telegram_id = $1",
            telegram_id,
        )
        return self._map(record) if record else None

    # Добавить эти методы в класс UserRepository

    async def update_settings(
        self,
        telegram_id: int,
        preferred_model: str | None = None,
        response_style: str | None = None,
    ) -> None:
        """Обновляет настройки пользователя."""
        if preferred_model is not None:
            await self._execute(
                "UPDATE users SET preferred_model=$2 WHERE telegram_id=$1",
                telegram_id, preferred_model,
            )
        if response_style is not None:
            await self._execute(
                "UPDATE users SET response_style=$2 WHERE telegram_id=$1",
                telegram_id, response_style,
            )

    async def increment_tokens(self, telegram_id: int, tokens: int) -> None:
        """Накапливает суммарные токены пользователя."""
        await self._execute(
            """
            UPDATE users
            SET total_tokens_used = COALESCE(total_tokens_used, 0) + $2
            WHERE telegram_id=$1
            """,
            telegram_id, tokens,
        )

    async def create(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        language_code: str = "ru",
    ) -> User:
        record = await self._fetchrow(
            """
            INSERT INTO users (telegram_id, username, first_name, last_name, language_code)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
            """,
            telegram_id, username, first_name, last_name, language_code,
        )
        user = self._map(record)
        logger.info(f"New user registered | telegram_id={telegram_id} | name={user.full_name}")
        return user

    async def get_or_create(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        language_code: str = "ru",
    ) -> tuple[User, bool]:
        """
        Возвращает (user, created).
        created=True если пользователь только что зарегистрирован.
        """
        existing = await self.get_by_telegram_id(telegram_id)
        if existing:
            # Обновляем имя/username если изменились
            await self._update_profile(existing, username, first_name, last_name)
            return existing, False

        user = await self.create(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
            language_code=language_code,
        )
        return user, True

    async def _update_profile(
        self,
        user: User,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
    ) -> None:
        """Обновляет профиль только если данные изменились."""
        if (
            user.username == username
            and user.first_name == first_name
            and user.last_name == last_name
        ):
            return

        await self._execute(
            """
            UPDATE users
            SET username=$2, first_name=$3, last_name=$4
            WHERE telegram_id=$1
            """,
            user.telegram_id, username, first_name, last_name,
        )

    async def mark_blocked(self, telegram_id: int, blocked: bool = True) -> None:
        await self._execute(
            "UPDATE users SET is_blocked=$2 WHERE telegram_id=$1",
            telegram_id, blocked,
        )

    async def count_total(self) -> int:
        return int(await self._fetchval("SELECT COUNT(*) FROM users") or 0)

    async def count_active_today(self) -> int:
        return int(await self._fetchval(
            """
            SELECT COUNT(DISTINCT user_id)
            FROM messages
            WHERE created_at >= NOW() - INTERVAL '24 hours'
            """
        ) or 0)
