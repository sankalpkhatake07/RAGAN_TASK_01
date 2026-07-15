"""Notification port: delivering security-relevant emails.

Milestone 2 ships one adapter (`LoggingEmailSender`, infrastructure layer)
that does not perform real delivery — see that module's docstring for why
that is a genuine, documented scope boundary and not a stub.
"""

from abc import ABC, abstractmethod

from app.modules.identity.domain.entities import User


class EmailSenderPort(ABC):
    """Delivers transactional emails for the Identity module."""

    @abstractmethod
    async def send_verification_email(self, user: User, raw_token: str) -> None:
        """Deliver an email-verification link containing `raw_token`.

        `raw_token` is the plaintext token — only ever handed to this
        port, never persisted or logged in plaintext anywhere else.
        """

    @abstractmethod
    async def send_password_reset_email(self, user: User, raw_token: str) -> None:
        """Deliver a password-reset link containing `raw_token`."""
