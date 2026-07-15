from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AskDoubtRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID
    question_text: str = Field(min_length=1, max_length=8000)
    notify_webhook_url: str | None = Field(default=None, max_length=2000)


class QuestionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    conversation_id: UUID
    source: str
    status: str
    question_text: str | None
    answer_id: UUID | None
    source_ocr_job_id: UUID | None
    is_bookmarked: bool
    is_favorited: bool
    created_at: datetime


class CitationResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    excerpt: str
    confidence: float
    chapter: str | None
    section: str | None
    page_number: int | None
    referenced: bool


class AnsweredQuestionResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: QuestionResponseSchema
    answer_text: str | None
    formatted_markdown: str | None
    citations: list[CitationResponseSchema]
    confidence_score: float | None
    grounding_score: float | None
    guardrail_passed: bool | None


class SetBookmarkRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bookmarked: bool


class SetFavoriteRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    favorited: bool


class SubmitFeedbackRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sentiment: str = Field(pattern="^(up|down|neutral)$")
    comment: str | None = Field(default=None, max_length=2000)


class FeedbackResponseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    question_id: UUID
    sentiment: str
    comment: str | None
    created_at: datetime
