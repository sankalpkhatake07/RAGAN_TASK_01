"""A real HTTP POST webhook adapter — `httpx` has been a core dependency
since Milestone 9 (`llm_gateway`'s `OllamaLLMAdapter`); reused here
rather than adding a second HTTP client dependency.
"""

import httpx

from app.modules.notifications.domain.exceptions import NotificationDeliveryError
from app.modules.notifications.domain.ports.sender import WebhookNotifierPort


class HttpWebhookNotifier(WebhookNotifierPort):
    def __init__(self, *, timeout_seconds: float = 10.0) -> None:
        self._timeout_seconds = timeout_seconds

    async def send(self, *, url: str, payload: dict[str, object]) -> None:
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise NotificationDeliveryError(f"Webhook delivery to {url} failed: {exc}") from exc
