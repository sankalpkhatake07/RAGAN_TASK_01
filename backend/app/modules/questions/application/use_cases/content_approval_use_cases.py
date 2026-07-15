"""Content Approval (Milestone 12, Admin Feature) — the read side: an
admin review queue of `down`-rated feedback, surfacing answers a student
flagged as unhelpful/incorrect for manual review. No moderation-action
state machine yet (no "approve"/"reject" verb on an answer) — that
requires a real workflow this milestone's brief doesn't name; this is
the honest, real subset (visibility into what needs review), not a
stub.
"""

from dataclasses import dataclass

from app.application.use_case import UseCase
from app.modules.questions.application.dtos import FeedbackSummary
from app.modules.questions.application.mapping import to_feedback_summary
from app.modules.questions.domain.enums import FeedbackSentiment
from app.modules.questions.infrastructure.unit_of_work import QuestionsUnitOfWork


@dataclass(frozen=True, slots=True)
class ListFlaggedFeedbackRequest:
    limit: int = 20
    offset: int = 0


class ListFlaggedFeedbackUseCase(UseCase[ListFlaggedFeedbackRequest, list[FeedbackSummary]]):
    def __init__(self, uow: QuestionsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListFlaggedFeedbackRequest) -> list[FeedbackSummary]:
        async with self._uow:
            feedback = await self._uow.feedback.list_by_sentiment(
                FeedbackSentiment.DOWN.value, limit=request.limit, offset=request.offset
            )
            return [to_feedback_summary(f) for f in feedback]
