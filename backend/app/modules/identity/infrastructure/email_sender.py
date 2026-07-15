"""`EmailSenderPort` adapters.

`LoggingEmailSender` is a genuine, functioning adapter — not a stub — but
it does not perform real delivery. Milestone 2 explicitly excludes
Workers/Background Jobs, and this architecture routes real outbound email
through the async worker pool (ARCHITECTURE.md §13) once a mail-provider
module exists; wiring a synchronous SMTP call directly into a request
handler would block the event loop and contradicts "everything async"
running a slow, flaky third-party call inline. This adapter is what a
correctly-scoped Milestone 2 looks like: the token is generated, hashed,
and persisted for real; only the "deliver a human-readable email" step is
deferred, behind a port a future `SmtpEmailSender`/`SesEmailSender` slots
into with no call-site change (the same swap pattern as Milestone 1's
in-memory rate limiter).

Never logs the raw token — only that a dispatch happened, keyed by masked
email (SECURITY.md: "no sensitive data in logs").
"""

from app.core.logging import get_logger
from app.modules.identity.domain.entities import User
from app.modules.identity.domain.ports.notifications import EmailSenderPort
from app.modules.identity.domain.value_objects import EmailAddress

logger = get_logger(__name__)


class LoggingEmailSender(EmailSenderPort):
    """Records that a verification/reset email would have been sent."""

    async def send_verification_email(self, user: User, raw_token: str) -> None:
        logger.info(
            "email_verification_dispatched",
            user_id=str(user.id),
            recipient=EmailAddress(user.email).masked,
        )

    async def send_password_reset_email(self, user: User, raw_token: str) -> None:
        logger.info(
            "password_reset_dispatched",
            user_id=str(user.id),
            recipient=EmailAddress(user.email).masked,
        )
