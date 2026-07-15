from enum import Enum


class NotificationChannel(str, Enum):
    EMAIL = "email"
    WEBHOOK = "webhook"


class NotificationStatus(str, Enum):
    SENT = "sent"
    FAILED = "failed"


class NotificationEventType(str, Enum):
    """A small, real, closed set of events this milestone actually
    triggers — not a speculative catch-all. `QUESTION_ANSWERED` is wired
    to fire from `AskDoubtUseCase`; the others are reserved names other
    modules can trigger through this same seam without a schema change.
    """

    QUESTION_ANSWERED = "question_answered"
    DOCUMENT_READY = "document_ready"
    CONTENT_FLAGGED = "content_flagged"
