from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, computed_field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Telegram
    bot_token: str
    admin_ids: list[int] = []


    # Добавить в класс Settings:

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Payme
    payme_merchant_id: str = ""
    payme_secret_key:  str = ""
    payme_test_mode:   bool = True

    # Click
    click_merchant_id:      str = ""
    click_service_id:       str = ""
    click_secret_key:       str = ""
    click_merchant_user_id: str = ""

    # Uzum Bank
    uzum_merchant_id: str = ""
    uzum_secret_key:  str = ""
    uzum_terminal_id: str = ""

    # Alif
    alif_merchant_id: str = ""
    alif_secret_key:  str = ""

    # Webhook сервер
    webhook_host: str = "0.0.0.0"
    webhook_port: int  = 8080

    # OpenAI
    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    openai_max_tokens: int = 2000
    openai_temperature: float = 0.7
    openai_system_prompt: str = (
        "You are a helpful assistant. "
        "Answer clearly and concisely. "
        "If you don't know something, say so honestly."
    )

    # Anthropic (опционально)
    anthropic_api_key: str = ""

    # PostgreSQL
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "chatgpt_bot"
    db_user: str = "postgres"
    db_password: str
    db_pool_min: int = 2
    db_pool_max: int = 10

    # Файлы
    max_document_size_mb: float = 10.0
    max_image_size_mb: float = 20.0
    max_voice_duration_sec: int = 300       # 5 минут
    temp_dir: str = "/tmp/chatgpt_bot"

    # Лимиты
    daily_message_limit: int = 100          # для новых пользователей
    context_depth: int = 20

    # App
    log_level: str = "INFO"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def asyncpg_dsn(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def max_document_bytes(self) -> int:
        return int(self.max_document_size_mb * 1024 * 1024)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def max_image_bytes(self) -> int:
        return int(self.max_image_size_mb * 1024 * 1024)

    @field_validator("admin_ids", mode="before")
    @classmethod
    def parse_admin_ids(cls, v: str | list) -> list[int]:
        if isinstance(v, list):
            return [int(i) for i in v]
        if isinstance(v, str):
            return [int(i.strip()) for i in v.split(",") if i.strip()]
        return []


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
