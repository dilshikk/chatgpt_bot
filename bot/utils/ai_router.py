from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from loguru import logger

from config.settings import settings


class AIProvider(StrEnum):
    OPENAI    = "openai"
    ANTHROPIC = "anthropic"


@dataclass(frozen=True, slots=True)
class ModelInfo:
    provider:    AIProvider
    model_id:    str
    label:       str          # отображается пользователю
    description: str
    supports_vision:  bool = False
    supports_voice:   bool = False
    cost_tier: Literal["cheap", "medium", "expensive"] = "medium"


# ─── Реестр доступных моделей ────────────────────────────────────────────────
MODELS: dict[str, ModelInfo] = {
    "gpt-4o-mini": ModelInfo(
        provider=AIProvider.OPENAI,
        model_id="gpt-4o-mini",
        label="GPT-4o Mini ⚡",
        description="Быстрый и дешёвый. Для обычных задач.",
        supports_vision=True,
        cost_tier="cheap",
    ),
    "gpt-4o": ModelInfo(
        provider=AIProvider.OPENAI,
        model_id="gpt-4o",
        label="GPT-4o 🧠",
        description="Мощный. Для сложных задач и анализа.",
        supports_vision=True,
        cost_tier="expensive",
    ),
    "claude-3-5-haiku": ModelInfo(
        provider=AIProvider.ANTHROPIC,
        model_id="claude-3-5-haiku-20241022",
        label="Claude 3.5 Haiku 🌿",
        description="Быстрый Claude. Отлично для текстов.",
        cost_tier="cheap",
    ),
    "claude-3-5-sonnet": ModelInfo(
        provider=AIProvider.OPENAI,
        model_id="claude-3-5-sonnet-20241022",
        label="Claude 3.5 Sonnet ✨",
        description="Лучший для кода и аналитики.",
        cost_tier="medium",
    ),
}

DEFAULT_MODEL = "gpt-4o-mini"


def get_model(model_key: str) -> ModelInfo:
    return MODELS.get(model_key, MODELS[DEFAULT_MODEL])


def get_available_models(include_anthropic: bool = True) -> list[tuple[str, ModelInfo]]:
    result = []
    for key, info in MODELS.items():
        if info.provider == AIProvider.ANTHROPIC and not include_anthropic:
            continue
        if info.provider == AIProvider.ANTHROPIC and not settings.anthropic_api_key:
            continue
        result.append((key, info))
    return result


# ─── AI Router ───────────────────────────────────────────────────────────────

class AIRouter:
    """
    Единая точка входа для всех AI-запросов.
    Выбирает провайдера по ключу модели и делегирует вызов.
    """

    def __init__(self) -> None:
        from bot.utils.openai_client import openai_client
        self._openai = openai_client

        self._anthropic = None
        if settings.anthropic_api_key:
            try:
                from bot.utils.anthropic_client import anthropic_client
                self._anthropic = anthropic_client
            except ImportError:
                logger.warning("anthropic package not installed")

    async def chat(
        self,
        model_key: str,
        user_message: str,
        history: list | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, int]:
        """
        Returns: (response_text, tokens_used)
        """
        model = get_model(model_key)
        logger.info(f"AI request | model={model_key} | provider={model.provider}")

        if model.provider == AIProvider.ANTHROPIC:
            if not self._anthropic:
                logger.warning("Anthropic not configured, falling back to OpenAI")
                return await self._openai.chat_with_tokens(
                    user_message, history, system_prompt
                )
            return await self._anthropic.chat_with_tokens(
                model_id=model.model_id,
                user_message=user_message,
                history=history,
                system_prompt=system_prompt,
            )

        # OpenAI (default)
        return await self._openai.chat_with_tokens(
            user_message=user_message,
            history=history,
            system_prompt=system_prompt,
            model_override=model.model_id,
        )

    async def chat_with_image(
        self,
        model_key: str,
        user_message: str,
        image_base64: str,
        image_mime: str = "image/jpeg",
    ) -> tuple[str, int]:
        """Vision-запрос с изображением."""
        model = get_model(model_key)
        if not model.supports_vision:
            model_key = "gpt-4o"   # fallback на vision-модель
        return await self._openai.chat_with_image(
            user_message=user_message,
            image_base64=image_base64,
            image_mime=image_mime,
            model_override=get_model(model_key).model_id,
        )


ai_router = AIRouter()
