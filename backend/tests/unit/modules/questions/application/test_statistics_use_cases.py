from uuid import uuid4

from app.modules.questions.application.use_cases.statistics_use_cases import (
    GetQuestionStatisticsUseCase,
    GetResponseQualityUseCase,
    StatisticsRequest,
)
from app.modules.questions.domain.entities import Question, QuestionFeedback
from app.modules.questions.domain.enums import FeedbackSentiment, QuestionSource
from tests.unit.modules.questions.application.fakes import FakeQuestionsUnitOfWork


async def test_get_question_statistics_counts_recent_questions() -> None:
    uow = FakeQuestionsUnitOfWork()
    await uow.questions.add(
        Question(user_id=uuid4(), conversation_id=uuid4(), source=QuestionSource.TEXT)
    )
    await uow.questions.add(
        Question(user_id=uuid4(), conversation_id=uuid4(), source=QuestionSource.TEXT)
    )

    result = await GetQuestionStatisticsUseCase(uow).execute(StatisticsRequest(since_hours=24))
    assert result.total_questions == 2


async def test_get_response_quality_computes_satisfaction_rate() -> None:
    uow = FakeQuestionsUnitOfWork()
    question_id = uuid4()
    await uow.feedback.add(
        QuestionFeedback(question_id=question_id, user_id=uuid4(), sentiment=FeedbackSentiment.UP)
    )
    await uow.feedback.add(
        QuestionFeedback(question_id=question_id, user_id=uuid4(), sentiment=FeedbackSentiment.UP)
    )
    await uow.feedback.add(
        QuestionFeedback(question_id=question_id, user_id=uuid4(), sentiment=FeedbackSentiment.DOWN)
    )

    result = await GetResponseQualityUseCase(uow).execute(StatisticsRequest(since_hours=24))
    assert result.up_count == 2
    assert result.down_count == 1
    assert result.satisfaction_rate == 2 / 3


async def test_get_response_quality_is_zero_with_no_feedback() -> None:
    uow = FakeQuestionsUnitOfWork()
    result = await GetResponseQualityUseCase(uow).execute(StatisticsRequest())
    assert result.satisfaction_rate == 0.0
