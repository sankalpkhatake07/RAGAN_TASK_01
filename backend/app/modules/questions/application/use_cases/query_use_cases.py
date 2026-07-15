"""Read-only query use cases: Conversation History (list), Question
Search, Bookmark/Favorite toggles, Feedback."""

from uuid import UUID

from app.application.use_case import UseCase
from app.modules.questions.application.dtos import (
    FeedbackSummary,
    ListQuestionsRequest,
    QuestionSummary,
    SearchQuestionsRequest,
    SetBookmarkRequest,
    SetFavoriteRequest,
    SubmitFeedbackRequest,
)
from app.modules.questions.application.mapping import to_feedback_summary, to_question_summary
from app.modules.questions.domain.entities import Question, QuestionFeedback
from app.modules.questions.domain.exceptions import QuestionNotFoundError
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork


class ListQuestionsUseCase(UseCase[ListQuestionsRequest, list[QuestionSummary]]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListQuestionsRequest) -> list[QuestionSummary]:
        async with self._uow:
            questions = await self._uow.questions.list_for_user(
                request.actor_id,
                bookmarked_only=request.bookmarked_only,
                favorited_only=request.favorited_only,
                limit=request.limit,
                offset=request.offset,
            )
            return [to_question_summary(q) for q in questions]


class SearchQuestionsUseCase(UseCase[SearchQuestionsRequest, list[QuestionSummary]]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: SearchQuestionsRequest) -> list[QuestionSummary]:
        async with self._uow:
            questions = await self._uow.questions.search_for_user(
                request.actor_id, query_text=request.query_text, limit=request.limit
            )
            return [to_question_summary(q) for q in questions]


async def _load_owned_question(
    uow: QuestionsUnitOfWork, question_id: UUID, actor_id: UUID
) -> Question:
    question = await uow.questions.get_by_id_for_user(question_id, user_id=actor_id)
    if question is None:
        raise QuestionNotFoundError(f"Question {question_id} not found")
    return question


class SetBookmarkUseCase(UseCase[SetBookmarkRequest, QuestionSummary]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: SetBookmarkRequest) -> QuestionSummary:
        async with self._uow:
            question = await _load_owned_question(self._uow, request.question_id, request.actor_id)
            question.set_bookmarked(request.bookmarked)
            await self._uow.questions.save(question)
            await self._uow.commit()
        return to_question_summary(question)


class SetFavoriteUseCase(UseCase[SetFavoriteRequest, QuestionSummary]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: SetFavoriteRequest) -> QuestionSummary:
        async with self._uow:
            question = await _load_owned_question(self._uow, request.question_id, request.actor_id)
            question.set_favorited(request.favorited)
            await self._uow.questions.save(question)
            await self._uow.commit()
        return to_question_summary(question)


class SubmitFeedbackUseCase(UseCase[SubmitFeedbackRequest, FeedbackSummary]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: SubmitFeedbackRequest) -> FeedbackSummary:
        async with self._uow:
            await _load_owned_question(self._uow, request.question_id, request.actor_id)
            feedback = QuestionFeedback(
                question_id=request.question_id,
                user_id=request.actor_id,
                sentiment=request.sentiment,
                comment=request.comment,
            )
            await self._uow.feedback.add(feedback)
            await self._uow.commit()
        return to_feedback_summary(feedback)
