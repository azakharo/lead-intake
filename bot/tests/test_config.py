import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings


def test_settings_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/lead-intake")
    monkeypatch.setenv("BACKEND_API_KEY", "test-api-key")
    monkeypatch.delenv("WEBHOOK_MAX_ATTEMPTS", raising=False)

    settings = get_settings()

    assert settings.n8n_webhook_url == "http://localhost:5678/webhook/lead-intake"
    assert settings.webhook_max_attempts == 3
    assert settings.backend_api_key == "test-api-key"


def test_webhook_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("BACKEND_API_KEY", "test-api-key")
    monkeypatch.delenv("N8N_WEBHOOK_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings()  # pyright: ignore[reportCallIssue]
