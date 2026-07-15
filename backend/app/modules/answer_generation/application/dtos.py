"""Application-layer DTOs for Answer Generation."""

from dataclasses import dataclass, field
from uuid import UUID

from app.modules.citation.application.dtos import RetrievedBlockInput


@dataclass(frozen=True, slots=True)
class GenerateAnswerRequest:
    conversation_id: UUID
    user_id: UUID
    tenant_id: UUID | None
    question_text: str
    retrieved_blocks: list[RetrievedBlockInput]
    memory_summary: str = ""
    memory_recent_turns: list[dict[str, object]] = field(default_factory=list)
    prompt_template_key: str = "question_answering_grounding"
    model_capability_tag: str = "question_answering"


@dataclass(frozen=True, slots=True)
class CitationView:
    chunk_id: UUID
    excerpt: str
    confidence: float
    chapter: str | None
    section: str | None
    page_number: int | None
    referenced: bool


@dataclass(frozen=True, slots=True)
class GenerateAnswerResponse:
    answer_id: UUID
    question_text: str
    answer_text: str
    formatted_markdown: str
    formatted_json: dict[str, object]
    citations: list[CitationView]
    confidence_score: float
    grounding_score: float
    guardrail_flags: list[str]
    guardrail_passed: bool
    model_version_id: UUID | None
    prompt_version_id: UUID | None
