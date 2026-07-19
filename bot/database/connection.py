from __future__ import annotations

import asyncpg
from asyncpg import Pool
from loguru import logger

from config.settings import settings

_pool: Pool | None = None


async def create_pool() -> Pool:
    """Создаёт и возвращает пул соединений asyncpg."""
    global _pool
    _pool = await asyncpg.create_pool(
        dsn=settings.asyncpg_dsn,
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        command_timeout=30,
        # Автоматически конвертируем UUID и другие типы
        init=_init_connection,
    )
    logger.info(
        f"DB pool created | host={settings.db_host} | "
        f"db={settings.db_name} | pool={settings.db_pool_min}-{settings.db_pool_max}"
    )
    return _pool


async def _init_connection(conn: asyncpg.Connection) -> None:
    """Инициализация каждого соединения в пуле."""
    # Устанавливаем timezone
    await conn.execute("SET TIME ZONE 'UTC'")


async def close_pool() -> None:
    """Закрывает пул соединений."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
        logger.info("DB pool closed.")


def get_pool() -> Pool:
    if _pool is None:
        raise RuntimeError("Database pool is not initialized. Call create_pool() first.")
    return _pool


async def apply_migrations() -> None:
    """
    Применяет SQL-миграции из файлов.
    Простой механизм — без Alembic, читаем SQL напрямую.
    """
    import os

    pool = get_pool()
    migrations_dir = os.path.join(os.path.dirname(__file__), "migrations", "versions")

    # Создаём таблицу миграций если не существует
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version    VARCHAR(64)  PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        # Получаем уже применённые миграции
        applied = {
            row["version"]
            for row in await conn.fetch("SELECT version FROM schema_migrations")
        }

        # Применяем новые в алфавитном порядке
        migration_files = sorted(
            f for f in os.listdir(migrations_dir) if f.endswith(".sql")
        )

        for filename in migration_files:
            version = filename.replace(".sql", "")
            if version in applied:
                logger.debug(f"Migration already applied: {version}")
                continue

            filepath = os.path.join(migrations_dir, filename)
            with open(filepath, encoding="utf-8") as f:
                sql = f.read()

            try:
                await conn.execute(sql)
                logger.info(f"✅ Migration applied: {version}")
            except Exception:
                logger.exception(f"❌ Migration failed: {version}")
                raise
