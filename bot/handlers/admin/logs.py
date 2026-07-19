from __future__ import annotations

import os
import re
from pathlib import Path

from aiogram import Router
from aiogram.types import CallbackQuery

from bot.filters.admin import IsAdmin
from bot.keyboards.admin import logs_keyboard, back_to_panel_keyboard

router = Router()
router.callback_query.filter(IsAdmin())

LOG_FILE = Path("logs/bot.log")
MAX_MSG_LEN = 4000


@router.callback_query(lambda c: c.data == "adm:logs")
async def cb_logs_menu(callback: CallbackQuery) -> None:
    await callback.message.edit_text(  # type: ignore[union-attr]
        "📋 <b>Логи бота</b>\n\nВыберите режим просмотра:",
        reply_markup=logs_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "adm:logs:tail")
async def cb_logs_tail(callback: CallbackQuery) -> None:
    await callback.answer("Читаю логи...")
    lines = _read_tail(LOG_FILE, n=50)

    if not lines:
        await callback.message.edit_text(  # type: ignore[union-attr]
            "📋 Лог-файл пуст или не найден.",
            reply_markup=back_to_panel_keyboard(),
        )
        return

    text = "📋 <b>Последние 50 строк лога</b>\n\n<pre>" + _escape(lines) + "</pre>"
    await _send_long(callback, text)


@router.callback_query(lambda c: c.data == "adm:logs:errors")
async def cb_logs_errors(callback: CallbackQuery) -> None:
    await callback.answer("Фильтрую ошибки...")
    lines = _read_errors(LOG_FILE, max_lines=50)

    if not lines:
        await callback.message.edit_text(  # type: ignore[union-attr]
            "✅ Ошибок в последних записях не найдено.",
            reply_markup=back_to_panel_keyboard(),
        )
        return

    text = (
        f"⚠️ <b>Последние ошибки ({len(lines)} строк)</b>\n\n"
        f"<pre>{_escape(chr(10).join(lines))}</pre>"
    )
    await _send_long(callback, text)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _read_tail(path: Path, n: int = 50) -> str:
    """Читает последние n строк файла эффективно (без загрузки всего файла)."""
    if not path.exists():
        return ""
    with open(path, "rb") as f:
        # Перемещаемся с конца
        try:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            block = min(size, 1024 * 8)
            f.seek(-block, os.SEEK_END)
            data = f.read().decode("utf-8", errors="replace")
        except OSError:
            return ""
    lines = data.splitlines()[-n:]
    return "\n".join(lines)


def _read_errors(path: Path, max_lines: int = 100) -> list[str]:
    """Возвращает строки, содержащие ERROR или CRITICAL."""
    if not path.exists():
        return []
    pattern = re.compile(r"(ERROR|CRITICAL)", re.IGNORECASE)
    result: list[str] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if pattern.search(line):
                result.append(line.rstrip())
    return result[-max_lines:]


def _escape(text: str) -> str:
    """Экранирует HTML-символы для <pre> блока."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def _send_long(callback: CallbackQuery, text: str) -> None:
    """Отправляет длинный текст, обрезая до MAX_MSG_LEN."""
    if len(text) > MAX_MSG_LEN:
        text = text[:MAX_MSG_LEN] + "\n...</pre>\n<i>(обрезано)</i>"
    try:
        await callback.message.edit_text(  # type: ignore[union-attr]
            text, reply_markup=back_to_panel_keyboard()
        )
    except Exception:
        # Если edit не работает — отправляем новым сообщением
        await callback.message.answer(  # type: ignore[union-attr]
            text, reply_markup=back_to_panel_keyboard()
        )
