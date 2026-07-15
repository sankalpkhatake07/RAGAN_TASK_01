"""Domain exceptions for the Conversation Memory module."""

from app.domain.exceptions import NotFoundError


class ConversationMemoryNotFoundError(NotFoundError):
    """Raised when a conversation has no memory items at all."""
