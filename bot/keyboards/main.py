from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💬 Новый диалог"), KeyboardButton(text="⚙️ Настройки")],
            [KeyboardButton(text="❓ Помощь"), KeyboardButton(text="📊 Статистика")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Напишите сообщение...",
    )


def confirm_new_dialog_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, начать заново", callback_data="confirm_new_dialog")
    builder.button(text="❌ Отмена", callback_data="cancel_new_dialog")
    builder.adjust(2)
    return builder.as_markup()
