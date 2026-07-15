"""Repository ports for `questions`."""

from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.questions.domain.entities import Question, QuestionFeedback


class QuestionRepositoryPort(RepositoryPort[Question]):
    @abstractmethod
    async def save(self, entity: Question) -> None: ...

    @abstractmethod
    async def get_by_id_for_user(self, question_id: UUID, *, user_id: UUID) -> Question | None: ...

    @abstractmethod
    async def list_for_user(
        self,
        user_id: UUID,
        *,
        bookmarked_only: bool = False,
        favorited_only: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Question]: ...

    @abstractmethod
    async def search_for_user(
        self, user_id: UUID, *, query_text: str, limit: int = 20
    ) -> list[Question]: ...

    @abstractmethod
    async def count_since(self, *, since: datetime) -> int:
        """Total questions created since `since` — Analytics' Question
        Statistics metric."""


class QuestionFeedbackRepositoryPort(RepositoryPort[QuestionFeedback]):
    @abstractmethod
    async def list_for_question(self, question_id: UUID) -> list[QuestionFeedback]: ...

    @abstractmethod
    async def count_by_sentiment_since(self, *, since: datetime) -> dict[str, int]:
        """Analytics' Response Quality metric."""

    @abstractmethod
    async def list_by_sentiment(
        self, sentiment: str, *, limit: int = 20, offset: int = 0
    ) -> list[QuestionFeedback]:
        """Newest-first feedback matching `sentiment` — Content Approval's
        admin review queue (flagging `down`-rated answers for review)."""
