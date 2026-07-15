"""Question Orchestration domain entities — the module that finally
wires together OCR (uploads), Retrieval, Memory, and Answer Generation
into one student-facing capability, all of which existed independently
since Milestones 4-11 with no caller connecting them.
"""

from dataclasses import dataclass
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.questions.domain.enums import FeedbackSentiment, QuestionSource, QuestionStatus
from app.modules.questions.domain.exceptions import IllegalQuestionStateError


@dataclass(kw_only=True)
class Question(AggregateRoot):
    user_id: UUID
    tenant_id: UUID | None = None
    conversation_id: UUID
    source: QuestionSource
    status: QuestionStatus = QuestionStatus.PENDING
    question_text: str | None = None
    source_ocr_job_id: UUID | None = None
    answer_id: UUID | None = None
    is_bookmarked: bool = False
    is_favorited: bool = False

    def mark_answered(self, *, question_text: str, answer_id: UUID) -> None:
        if self.status not in (QuestionStatus.PENDING, QuestionStatus.PROCESSING_OCR):
            raise IllegalQuestionStateError(
                f"Cannot mark question {self.id} answered from status {self.status.value}"
            )
        self.question_text = question_text
        self.answer_id = answer_id
        self.status = QuestionStatus.ANSWERED
        self.touch()

    def mark_failed(self) -> None:
        if self.status == QuestionStatus.ANSWERED:
            raise IllegalQuestionStateError(f"Cannot fail an already-answered question {self.id}")
        self.status = QuestionStatus.FAILED
        self.touch()

    def set_bookmarked(self, value: bool) -> None:
        self.is_bookmarked = value
        self.touch()

    def set_favorited(self, value: bool) -> None:
        self.is_favorited = value
        self.touch()


@dataclass(kw_only=True)
class QuestionFeedback(AggregateRoot):
    """Conceptually child data of `Question`, but given its own
    aggregate/repository/table — like `PromptAuditEntry` (Milestone 10)
    — since Analytics (Milestone 12's Response Quality metric) and Admin
    Content Approval both need to query feedback independently across
    users/questions, not just as a nested list under one `Question`."""

    question_id: UUID
    user_id: UUID
    sentiment: FeedbackSentiment
    comment: str | None = None
