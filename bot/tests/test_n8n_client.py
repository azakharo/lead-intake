import json

import httpx
import pytest

from app.n8n_client import LeadPayload, N8nClient, WebhookDeliveryError

PAYLOAD = LeadPayload(
    contact_name="Ivan Petrov",
    email="ivan@acme.io",
    company_name="Acme LLC",
    raw_request="Нужна автоматизация B2B-заявок",
    telegram_user_id=123456789,
)


async def test_submit_success_posts_contract() -> None:
    captured: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("http://n8n.test/webhook/lead-intake")
        assert request.headers.get("X-API-Key") == "test-api-key"
        captured.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    client = N8nClient(
        "http://n8n.test/webhook/lead-intake",
        api_key="test-api-key",
        transport=httpx.MockTransport(handler),
    )
    await client.submit_lead(PAYLOAD)

    assert captured == [
        {
            "contact_name": "Ivan Petrov",
            "email": "ivan@acme.io",
            "company_name": "Acme LLC",
            "raw_request": "Нужна автоматизация B2B-заявок",
            "telegram_user_id": 123456789,
        }
    ]


async def test_retries_network_errors_and_5xx() -> None:
    attempts = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("connection refused", request=request)
        if attempts == 2:
            return httpx.Response(503)
        return httpx.Response(200)

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    client = N8nClient(
        "http://n8n.test/webhook/lead-intake",
        api_key="test-api-key",
        max_attempts=3,
        retry_backoff=0.5,
        transport=httpx.MockTransport(handler),
        sleep=fake_sleep,
    )
    await client.submit_lead(PAYLOAD)

    assert attempts == 3
    assert sleeps == [0.5, 1.0]


async def test_raises_after_exhausting_attempts() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(500)

    async def fake_sleep(seconds: float) -> None:
        return None

    client = N8nClient(
        "http://n8n.test/webhook/lead-intake",
        api_key="test-api-key",
        max_attempts=3,
        transport=httpx.MockTransport(handler),
        sleep=fake_sleep,
    )
    with pytest.raises(WebhookDeliveryError):
        await client.submit_lead(PAYLOAD)

    assert attempts == 3


async def test_does_not_retry_4xx() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(404)

    async def fake_sleep(seconds: float) -> None:
        raise AssertionError("sleep must not be called on 4xx")

    client = N8nClient(
        "http://n8n.test/webhook/lead-intake",
        api_key="test-api-key",
        max_attempts=3,
        transport=httpx.MockTransport(handler),
        sleep=fake_sleep,
    )
    with pytest.raises(WebhookDeliveryError, match="HTTP 404"):
        await client.submit_lead(PAYLOAD)

    assert attempts == 1
