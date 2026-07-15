"""In-memory fakes for Questions application-layer unit tests."""

from datetime import datetime
from types import TracebackType
from uuid import UUID

from app.modules.questions.domain.entities import Question, QuestionFeedback


class FakeQuestionRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, Question] = {}

    async def get_by_id(self, entity_id: UUID) -> Question | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: Question) -> Question:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def save(self, entity: Question) -> None:
        self.by_id[entity.id] = entity

    async def get_by_id_for_user(self, question_id: UUID, *, user_id: UUID) -> Question | None:
        question = self.by_id.get(question_id)
        if question is not None and question.user_id == user_id:
            return question
        return None

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        bookmarked_only: bool = False,
        favorited_only: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Question]:
        results = [q for q in self.by_id.values() if q.user_id == user_id]
        if bookmarked_only:
            results = [q for q in results if q.is_bookmarked]
        if favorited_only:
            results = [q for q in results if q.is_favorited]
        results.sort(key=lambda q: q.created_at, reverse=True)
        return results[offset : offset + limit]

    async def search_for_user(
        self, user_id: UUID, *, query_text: str, limit: int = 20
    ) -> list[Question]:
        results = [
            q
            for q in self.by_id.values()
            if q.user_id == user_id
            and q.question_text
            and query_text.lower() in q.question_text.lower()
        ]
        return results[:limit]

    async def count_since(self, *, since: datetime) -> int:
        return len([q for q in self.by_id.values() if q.created_at >= since])


class FakeQuestionFeedbackRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, QuestionFeedback] = {}

    async def get_by_id(self, entity_id: UUID) -> QuestionFeedback | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: QuestionFeedback) -> QuestionFeedback:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_question(self, question_id: UUID) -> list[QuestionFeedback]:
        return [f for f in self.by_id.values() if f.question_id == question_id]

    async def count_by_sentiment_since(self, *, since: datetime) -> dict[str, int]:
        counts: dict[str, int] = {}
        for feedback in self.by_id.values():
            if feedback.created_at >= since:
                counts[feedback.sentiment.value] = counts.get(feedback.sentiment.value, 0) + 1
        return counts


class FakeQuestionsUnitOfWork:
    def __init__(self) -> None:
        self.questions = FakeQuestionRepository()
        self.feedback = FakeQuestionFeedbackRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeQuestionsUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass
