"""Real email delivery is out of scope for this sandbox (the same
"documented, honest stub" pattern `identity.LoggingEmailSender`
established in Milestone 2) — this adapter logs a masked recipient and
the subject, never the full body (which may contain student-specific
question/answer content), and is the concrete swap point a future real
SMTP/SES adapter replaces behind the identical `EmailNotifierPort`.
"""

from app.core.logging import get_logger
from app.modules.notifications.domain.ports.sender import EmailNotifierPort

logger = get_logger(__name__)


def _mask(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    visible = local[:1] if local else ""
    return f"{visible}***@{domain}"


class LoggingEmailNotifier(EmailNotifierPort):
    async def send(self, *, to: str, subject: str, body: str) -> None:
        logger.info("notification_email_dispatched", recipient=_mask(to), subject=subject)
