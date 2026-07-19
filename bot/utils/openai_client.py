from __future__ import annotations

import base64

from openai import AsyncOpenAI
from tenacity import (
    retry, stop_after_attempt,
    wait_exponential, retry_if_exception_type,
)
from openai import RateLimitError, APIConnectionError, APITimeoutError
from loguru import logger

from config.settings import settings


class Message:
    def __init__(self, role: str, content: str) -> None:
        self.role = role
        self.content = content

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


class OpenAIClient:
    def __init__(self) -> None:
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    @retry(
        retry=retry_if_exception_type(
            (RateLimitError, APIConnectionError, APITimeoutError)
        ),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def chat_with_tokens(
        self,
        user_message: str,
        history: list[Message] | None = None,
        system_prompt: str | None = None,
        model_override: str | None = None,
    ) -> tuple[str, int]:
        model = model_override or settings.openai_model
        messages: list[dict] = [
            {"role": "system", "content": system_prompt or settings.openai_system_prompt}
        ]
        if history:
            messages.extend(m.to_dict() for m in history)
        messages.append({"role": "user", "content": user_message})

        response = await self._client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=settings.openai_max_tokens,
            temperature=settings.openai_temperature,
        )
        answer = (response.choices[0].message.content or "").strip()
        tokens = response.usage.total_tokens if response.usage else 0
        logger.info(f"OpenAI chat | model={model} | tokens={tokens}")
        return answer, tokens

    async def chat_with_image(
        self,
        user_message: str,
        image_base64: str,
        image_mime: str = "image/jpeg",
        model_override: str | None = None,
    ) -> tuple[str, int]:
        model = model_override or "gpt-4o"
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{image_mime};base64,{image_base64}",
                            "detail": "auto",
                        },
                    },
                    {"type": "text", "text": user_message},
                ],
            }
        ]
        response = await self._client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=settings.openai_max_tokens,
        )
        answer = (response.choices[0].message.content or "").strip()
        tokens = response.usage.total_tokens if response.usage else 0
        logger.info(f"OpenAI vision | model={model} | tokens={tokens}")
        return answer, tokens

    async def transcribe_voice(self, audio_bytes: bytes, filename: str = "voice.ogg") -> str:
        """Транскрибирует аудио через Whisper."""
        import io
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename

        transcript = await self._client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            language="ru",          # автоопределение если убрать
            response_format="text",
        )
        logger.info(f"Whisper transcript | len={len(transcript)}")
        return transcript.strip()

    async def chat(
        self,
        user_message: str,
        history: list[Message] | None = None,
        system_prompt: str | None = None,
    ) -> str:
        text, _ = await self.chat_with_tokens(user_message, history, system_prompt)
        return text


openai_client = OpenAIClient()
