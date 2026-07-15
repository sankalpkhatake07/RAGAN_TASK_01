"""Domain exceptions for Answer Generation."""

from app.domain.exceptions import NotFoundError


class AnswerNotFoundError(NotFoundError):
    pass


class NoActivePromptAvailableError(NotFoundError):
    """Raised when the configured prompt template key has no `active`
    version yet — a real, actionable configuration gap (register and
    promote a prompt version first), not silently papered over with a
    hardcoded inline prompt (`CLAUDE.md`'s "never hardcode prompts")."""
