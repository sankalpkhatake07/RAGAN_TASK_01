from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.modules.questions.domain.enums import FeedbackSentiment, QuestionSource, QuestionStatus


@dataclass(frozen=True, slots=True)
class AskDoubtRequest:
    actor_id: UUID
    tenant_id: UUID | None
    conversation_id: UUID
    question_text: str
    notify_webhook_url: str | None = None
    """Optional — if set, a `question_answered` webhook notification
    fires once generation completes (Milestone 12, Notifications)."""


@dataclass(frozen=True, slots=True)
class SubmitQuestionFromUploadRequest:
    actor_id: UUID
    tenant_id: UUID | None
    conversation_id: UUID
    source: QuestionSource
    file_content: bytes
    file_name: str
    declared_content_type: str


@dataclass(frozen=True, slots=True)
class QuestionSummary:
    id: UUID
    conversation_id: UUID
    source: QuestionSource
    status: QuestionStatus
    question_text: str | None
    answer_id: UUID | None
    source_ocr_job_id: UUID | None
    is_bookmarked: bool
    is_favorited: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AnsweredQuestionDetail:
    question: QuestionSummary
    answer_text: str | None
    formatted_markdown: str | None
    citations: list[dict[str, object]]
    confidence_score: float | None
    grounding_score: float | None
    guardrail_passed: bool | None = None
    """`None` while no answer exists yet; otherwise the real guardrail
    verdict — `False` means `answer_text`/`formatted_markdown` above are
    already the safe refusal copy, not the model's raw output
    (`GenerateAnswerUseCase` never returns the raw text once a guardrail
    fails, see RELEASE_VALIDATION_REPORT.md Phase 12)."""


@dataclass(frozen=True, slots=True)
class GetQuestionRequest:
    question_id: UUID
    actor_id: UUID


@dataclass(frozen=True, slots=True)
class ListQuestionsRequest:
    actor_id: UUID
    bookmarked_only: bool = False
    favorited_only: bool = False
    limit: int = 20
    offset: int = 0


@dataclass(frozen=True, slots=True)
class SearchQuestionsRequest:
    actor_id: UUID
    query_text: str
    limit: int = 20


@dataclass(frozen=True, slots=True)
class SetBookmarkRequest:
    question_id: UUID
    actor_id: UUID
    bookmarked: bool


@dataclass(frozen=True, slots=True)
class SetFavoriteRequest:
    question_id: UUID
    actor_id: UUID
    favorited: bool


@dataclass(frozen=True, slots=True)
class SubmitFeedbackRequest:
    question_id: UUID
    actor_id: UUID
    sentiment: FeedbackSentiment
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class FeedbackSummary:
    id: UUID
    question_id: UUID
    sentiment: FeedbackSentiment
    comment: str | None
    created_at: datetime
