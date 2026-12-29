from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    telegram_bot_token: str = Field(min_length=1)
    n8n_webhook_url: str = Field(min_length=1)
    # Тот же ключ, что и для n8n -> FastAPI: n8n-вебхук принимает заявку
    # только при заголовке X-API-Key (credential FastAPI Backend X-API-Key)
    backend_api_key: str = Field(min_length=1)
    webhook_timeout_seconds: float = Field(default=10.0, gt=0)
    webhook_max_attempts: int = Field(default=3, ge=1)
    webhook_retry_backoff_seconds: float = Field(default=1.0, ge=0)


def get_settings() -> Settings:
    # Поля заполняются из переменных окружения во время выполнения.
    return Settings()  # pyright: ignore[reportCallIssue]
