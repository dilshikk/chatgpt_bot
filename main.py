import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from loguru import logger

from config.settings import settings
from bot.handlers import setup_routers
from bot.middlewares.throttling import ThrottlingMiddleware
from bot.middlewares.db import DatabaseMiddleware
from bot.utils.commands import set_default_commands
from database.connection import create_pool, close_pool, apply_migrations


def configure_logging() -> None:
    import sys
    logger.remove()
    logger.add(
        sys.stdout,
        level=settings.log_level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{line}</cyan> — "
            "<level>{message}</level>"
        ),
    )
    logger.add(
        "logs/bot.log",
        level="DEBUG",
        rotation="10 MB",
        retention="7 days",
        compression="zip",
        encoding="utf-8",
    )


async def on_startup(bot: Bot) -> None:
    logger.info("Connecting to database...")
    await create_pool()
    await apply_migrations()
    await set_default_commands(bot)
    logger.info(f"✅ Bot started | admins={settings.admin_ids}")


async def on_shutdown(bot: Bot, dispatcher: Dispatcher) -> None:
    await close_pool()
    await dispatcher.storage.close()
    logger.info("❌ Bot stopped.")


async def run() -> None:
    configure_logging()
    logger.info("Starting bot...")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())

    # Middlewares (порядок важен)
    dispatcher.message.middleware(ThrottlingMiddleware(rate_limit=1.0))
    dispatcher.message.middleware(DatabaseMiddleware())
    dispatcher.callback_query.middleware(DatabaseMiddleware())

    # Routers
    dispatcher.include_router(setup_routers())

    # Hooks
    dispatcher.startup.register(on_startup)
    dispatcher.shutdown.register(on_shutdown)

    await bot.delete_webhook(drop_pending_updates=True)

    try:
        # В функции run() обновить строку allowed_updates:
        await dispatcher.start_polling(
            bot,
            allowed_updates=[
                "message",
                "callback_query",
                "chat_member",
            ],
            close_bot_session=True,
        )
    except Exception:
        logger.exception("Critical polling error!")
        raise


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        logger.info("Stopped by user.")


if __name__ == "__main__":
    main()
