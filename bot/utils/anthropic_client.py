from __future__ import annotations

import anthropic
from loguru import logger
from tenacity import (
    retry, stop_after_attempt,
    wait_exponential, retry_if_exception_type,
)

from config.settings import settings
from bot.utils.openai_client import Message


class AnthropicClient:
    def __init__(self) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    @retry(
        retry=retry_if_exception_type(
            (anthropic.RateLimitError, anthropic.APIConnectionError)
        ),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def chat_with_tokens(
        self,
        model_id: str,
        user_message: str,
        history: list[Message] | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, int]:
        messages: list[dict[str, str]] = []
        if history:
            messages.extend(m.to_dict() for m in history)
        messages.append({"role": "user", "content": user_message})

        response = await self._client.messages.create(
            model=model_id,
            max_tokens=settings.openai_max_tokens,
            system=system_prompt or settings.openai_system_prompt,
            messages=messages,
        )
        answer = response.content[0].text if response.content else ""
        tokens = (
            response.usage.input_tokens + response.usage.output_tokens
            if response.usage else 0
        )
        logger.info(f"Anthropic | model={model_id} | tokens={tokens}")
        return answer.strip(), tokens


anthropic_client = AnthropicClient()
