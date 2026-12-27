from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    backend_api_key: str

    model_config = SettingsConfigDict(extra="ignore")


@lru_cache
def get_settings() -> Settings:
    # Fields are populated from environment variables at runtime.
    return Settings()  # pyright: ignore[reportCallIssue]
