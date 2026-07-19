from __future__ import annotations

import os
import tempfile
from pathlib import Path

import aiofiles
import aiohttp
from loguru import logger

from config.settings import settings


class VoiceProcessor:
    """Скачивает и подготавливает голосовое сообщение для Whisper."""

    async def download_and_transcribe(
        self,
        bot_token: str,
        file_id: str,
        duration: int,
    ) -> str:
        """
        Скачивает голосовое сообщение по file_id и транскрибирует его.

        Returns:
            Транскрибированный текст.

        Raises:
            ValueError: если длительность превышает лимит.
        """
        if duration > settings.max_voice_duration_sec:
            raise ValueError(
                f"Голосовое сообщение слишком длинное "
                f"({duration}с). Максимум {settings.max_voice_duration_sec}с."
            )

        audio_bytes = await self._download_file(bot_token, file_id)
        logger.info(f"Voice downloaded | size={len(audio_bytes)} bytes | duration={duration}s")

        from bot.utils.openai_client import openai_client
        return await openai_client.transcribe_voice(audio_bytes, filename="voice.ogg")

    async def _download_file(self, bot_token: str, file_id: str) -> bytes:
        """Скачивает файл через Telegram Bot API."""
        api_base = f"https://api.telegram.org/bot{bot_token}"

        async with aiohttp.ClientSession() as session:
            # Получаем file_path
            async with session.get(
                f"{api_base}/getFile", params={"file_id": file_id}
            ) as resp:
                data = await resp.json()
                if not data.get("ok"):
                    raise RuntimeError(f"getFile failed: {data}")
                file_path = data["result"]["file_path"]

            # Скачиваем файл
            async with session.get(
                f"https://api.telegram.org/file/bot{bot_token}/{file_path}"
            ) as resp:
                return await resp.read()


voice_processor = VoiceProcessor()
