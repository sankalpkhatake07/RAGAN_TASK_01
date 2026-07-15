"""Published, read-only statistics use cases for `app.modules.analytics`
(Milestone 12) — Question Statistics and Response Quality. Both reuse
repository methods that have existed since Milestone 12 Phase 1
(`count_since`, `count_by_sentiment_since`) but had no caller until now.
"""

from dataclasses import dataclass
from datetime import timedelta

from app.application.use_case import UseCase
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork
from app.shared.utils.datetime_utils import utc_now


@dataclass(frozen=True, slots=True)
class StatisticsRequest:
    since_hours: int = 24


@dataclass(frozen=True, slots=True)
class QuestionStatisticsResponse:
    total_questions: int


class GetQuestionStatisticsUseCase(UseCase[StatisticsRequest, QuestionStatisticsResponse]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: StatisticsRequest) -> QuestionStatisticsResponse:
        since = utc_now() - timedelta(hours=request.since_hours)
        async with self._uow:
            total = await self._uow.questions.count_since(since=since)
            return QuestionStatisticsResponse(total_questions=total)


@dataclass(frozen=True, slots=True)
class ResponseQualityResponse:
    up_count: int
    down_count: int
    neutral_count: int
    satisfaction_rate: float


class GetResponseQualityUseCase(UseCase[StatisticsRequest, ResponseQualityResponse]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: StatisticsRequest) -> ResponseQualityResponse:
        since = utc_now() - timedelta(hours=request.since_hours)
        async with self._uow:
            counts = await self._uow.feedback.count_by_sentiment_since(since=since)

        up = counts.get("up", 0)
        down = counts.get("down", 0)
        neutral = counts.get("neutral", 0)
        total = up + down + neutral
        satisfaction_rate = up / total if total else 0.0
        return ResponseQualityResponse(
            up_count=up, down_count=down, neutral_count=neutral, satisfaction_rate=satisfaction_rate
        )
