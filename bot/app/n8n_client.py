import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass

import httpx

logger = logging.getLogger(__name__)


class WebhookDeliveryError(RuntimeError):
    """Не удалось доставить заявку в n8n webhook."""


@dataclass(frozen=True)
class LeadPayload:
    contact_name: str
    email: str
    company_name: str
    raw_request: str
    telegram_user_id: int

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class N8nClient:
    def __init__(
        self,
        webhook_url: str,
        *,
        api_key: str,
        timeout: float = 10.0,
        max_attempts: int = 3,
        retry_backoff: float = 1.0,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._webhook_url = webhook_url
        self._headers = {"X-API-Key": api_key}
        self._timeout = timeout
        self._max_attempts = max(1, max_attempts)
        self._retry_backoff = retry_backoff
        self._transport = transport
        self._sleep = sleep

    async def submit_lead(self, payload: LeadPayload) -> None:
        body = payload.as_dict()
        last_error = "unknown error"
        async with httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
        ) as client:
            for attempt in range(1, self._max_attempts + 1):
                try:
                    response = await client.post(
                        self._webhook_url, json=body, headers=self._headers
                    )
                except httpx.HTTPError as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                else:
                    if response.is_success:
                        return
                    if 400 <= response.status_code < 500:
                        raise WebhookDeliveryError(
                            f"n8n webhook rejected request: HTTP {response.status_code}"
                        )
                    last_error = f"HTTP {response.status_code}"

                logger.warning(
                    "Webhook attempt %d/%d failed: %s",
                    attempt,
                    self._max_attempts,
                    last_error,
                )
                if attempt < self._max_attempts:
                    await self._sleep(self._retry_backoff * 2 ** (attempt - 1))

        raise WebhookDeliveryError(
            f"n8n webhook unavailable after {self._max_attempts} attempts: {last_error}"
        )
