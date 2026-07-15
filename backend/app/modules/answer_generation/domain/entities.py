"""Answer Generation domain entities.

`Answer` is the aggregate root, and the first real FK target for
`llm_requests.answer_id` (nullable and FK-less since Milestone 9,
documented then as a forward-compatible placeholder for exactly this
module). Citations are embedded on the row as plain data (via the
infrastructure layer's JSON column), not a separate aggregate/table —
`citation`'s own `Citation` value object has no independent lifecycle
apart from the `Answer` it's attached to (see `citation.domain.entities`
module docstring).
"""

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.base_entity import AggregateRoot


@dataclass(frozen=True, slots=True)
class AnswerCitation:
    chunk_id: UUID
    excerpt: str
    confidence: float
    chapter: str | None
    section: str | None
    page_number: int | None
    referenced: bool


@dataclass(kw_only=True)
class Answer(AggregateRoot):
    conversation_id: UUID
    user_id: UUID
    tenant_id: UUID | None = None
    question_text: str
    answer_text: str
    formatted_markdown: str
    citations: list[AnswerCitation] = field(default_factory=list)
    confidence_score: float
    grounding_score: float
    guardrail_flags: list[str] = field(default_factory=list)
    guardrail_passed: bool = True
    model_version_id: UUID | None = None
    prompt_version_id: UUID | None = None
    llm_request_log_id: UUID | None = None

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence_score <= 1.0):
            raise ValueError("confidence_score must be between 0 and 1")
        if not (0.0 <= self.grounding_score <= 1.0):
            raise ValueError("grounding_score must be between 0 and 1")
