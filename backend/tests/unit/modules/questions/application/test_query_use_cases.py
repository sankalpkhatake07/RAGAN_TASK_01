from uuid import uuid4

import pytest

from app.modules.questions.application.dtos import (
    ListQuestionsRequest,
    SearchQuestionsRequest,
    SetBookmarkRequest,
    SetFavoriteRequest,
    SubmitFeedbackRequest,
)
from app.modules.questions.application.use_cases.query_use_cases import (
    ListQuestionsUseCase,
    SearchQuestionsUseCase,
    SetBookmarkUseCase,
    SetFavoriteUseCase,
    SubmitFeedbackUseCase,
)
from app.modules.questions.domain.entities import Question
from app.modules.questions.domain.enums import FeedbackSentiment, QuestionSource, QuestionStatus
from app.modules.questions.domain.exceptions import QuestionNotFoundError
from tests.unit.modules.questions.application.fakes import FakeQuestionsUnitOfWork


def _answered_question(user_id, text: str = "What is X?") -> Question:  # type: ignore[no-untyped-def]
    return Question(
        user_id=user_id,
        conversation_id=uuid4(),
        source=QuestionSource.TEXT,
        status=QuestionStatus.ANSWERED,
        question_text=text,
    )


async def test_list_questions_filters_by_owner_and_bookmark() -> None:
    uow = FakeQuestionsUnitOfWork()
    user_id = uuid4()
    q1 = _answered_question(user_id)
    q2 = _answered_question(user_id)
    q2.set_bookmarked(True)
    await uow.questions.add(q1)
    await uow.questions.add(q2)
    await uow.questions.add(_answered_question(uuid4()))  # another user

    results = await ListQuestionsUseCase(uow).execute(
        ListQuestionsRequest(actor_id=user_id, bookmarked_only=True)
    )
    assert len(results) == 1
    assert results[0].id == q2.id


async def test_search_questions_matches_substring() -> None:
    uow = FakeQuestionsUnitOfWork()
    user_id = uuid4()
    await uow.questions.add(_answered_question(user_id, text="explain photosynthesis"))
    await uow.questions.add(_answered_question(user_id, text="what is a derivative"))

    results = await SearchQuestionsUseCase(uow).execute(
        SearchQuestionsRequest(actor_id=user_id, query_text="derivative")
    )
    assert len(results) == 1
    assert "derivative" in (results[0].question_text or "")


async def test_set_bookmark_toggles_and_rejects_other_users_question() -> None:
    uow = FakeQuestionsUnitOfWork()
    user_id = uuid4()
    question = _answered_question(user_id)
    await uow.questions.add(question)

    result = await SetBookmarkUseCase(uow).execute(
        SetBookmarkRequest(question_id=question.id, actor_id=user_id, bookmarked=True)
    )
    assert result.is_bookmarked is True

    with pytest.raises(QuestionNotFoundError):
        await SetBookmarkUseCase(uow).execute(
            SetBookmarkRequest(question_id=question.id, actor_id=uuid4(), bookmarked=True)
        )


async def test_set_favorite_toggles() -> None:
    uow = FakeQuestionsUnitOfWork()
    user_id = uuid4()
    question = _answered_question(user_id)
    await uow.questions.add(question)

    result = await SetFavoriteUseCase(uow).execute(
        SetFavoriteRequest(question_id=question.id, actor_id=user_id, favorited=True)
    )
    assert result.is_favorited is True


async def test_submit_feedback_persists_and_rejects_unowned_question() -> None:
    uow = FakeQuestionsUnitOfWork()
    user_id = uuid4()
    question = _answered_question(user_id)
    await uow.questions.add(question)

    result = await SubmitFeedbackUseCase(uow).execute(
        SubmitFeedbackRequest(
            question_id=question.id,
            actor_id=user_id,
            sentiment=FeedbackSentiment.UP,
            comment="Helpful!",
        )
    )
    assert result.sentiment is FeedbackSentiment.UP
    assert len(uow.feedback.by_id) == 1

    with pytest.raises(QuestionNotFoundError):
        await SubmitFeedbackUseCase(uow).execute(
            SubmitFeedbackRequest(
                question_id=question.id, actor_id=uuid4(), sentiment=FeedbackSentiment.DOWN
            )
        )
