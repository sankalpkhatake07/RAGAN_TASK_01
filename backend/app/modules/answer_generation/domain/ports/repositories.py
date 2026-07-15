"""Repository port for the `Answer` aggregate."""

from abc import abstractmethod
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.answer_generation.domain.entities import Answer


class AnswerRepositoryPort(RepositoryPort[Answer]):
    @abstractmethod
    async def list_for_conversation(self, conversation_id: UUID) -> list[Answer]:
        """Every answer for a conversation, newest first."""
