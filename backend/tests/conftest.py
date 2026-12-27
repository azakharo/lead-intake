import os

os.environ["BACKEND_API_KEY"] = "test-api-key"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings

get_settings.cache_clear()

from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402

API_KEY_HEADERS = {"X-API-Key": "test-api-key"}


@pytest.fixture(autouse=True)
def clean_leads_table():
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE leads CASCADE"))
    yield
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE leads CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def auth_client() -> TestClient:
    return TestClient(app, headers=API_KEY_HEADERS)


@pytest.fixture
def lead_payload() -> dict[str, object]:
    return {
        "contact_name": "  Ivan Petrov ",
        "email": "  Ivan@Acme.IO ",
        "company_name": " Acme LLC ",
        "raw_request": " Need CRM automation ",
        "telegram_user_id": 123456789,
    }
