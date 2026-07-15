"""Notification delivery ports — Email and Webhook, kept as two
narrow, single-method ports (not one generic `send(channel, ...)`
port) since their payloads are shaped completely differently (a
subject+body vs. an arbitrary JSON payload) and a caller always knows
which channel it wants at the call site.
"""

from abc import ABC, abstractmethod


class EmailNotifierPort(ABC):
    @abstractmethod
    async def send(self, *, to: str, subject: str, body: str) -> None: ...


class WebhookNotifierPort(ABC):
    @abstractmethod
    async def send(self, *, url: str, payload: dict[str, object]) -> None: ...
