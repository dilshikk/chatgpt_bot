from aiogram import Bot
from aiogram.types import (
    BotCommand,
    BotCommandScopeDefault,
    BotCommandScopeChat,
)

from config.settings import settings


async def set_default_commands(bot: Bot) -> None:
    # Команды для обычных пользователей
    await bot.set_my_commands(
        [
            BotCommand(command="start",    description="🚀 Запустить бота"),
            BotCommand(command="new",      description="🔄 Новый диалог"),
            BotCommand(command="stats",    description="📊 Моя статистика"),
            BotCommand(command="help",     description="❓ Помощь"),
        ],
        scope=BotCommandScopeDefault(),
    )

    # Команды для администраторов (дополнительная /admin)
    admin_commands = [
        BotCommand(command="start",  description="🚀 Запустить бота"),
        BotCommand(command="new",    description="🔄 Новый диалог"),
        BotCommand(command="stats",  description="📊 Моя статистика"),
        BotCommand(command="help",   description="❓ Помощь"),
        BotCommand(command="admin",  description="🛠 Админ-панель"),
        BotCommand(command="cancel", description="❌ Отмена действия"),
    ]
    for admin_id in settings.admin_ids:
        try:
            await bot.set_my_commands(
                admin_commands,
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except Exception:
            pass  # Если админ ещё не запустил бота
