"""Application-layer DTOs for the Citation Engine."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RetrievedBlockInput:
    """Structural stand-in for `retrieval.ContextBlockResult` — see
    `domain.citation_extractor.RetrievedBlock` for why this module
    doesn't import `retrieval`'s DTO directly."""

    content: str
    chunk_ids: list[UUID]
    score: float
    chapter: str | None
    section: str | None


@dataclass(frozen=True, slots=True)
class BuildCitationsRequest:
    answer_text: str
    blocks: list[RetrievedBlockInput]


@dataclass(frozen=True, slots=True)
class CitationResult:
    chunk_id: UUID
    excerpt: str
    confidence: float
    chapter: str | None
    section: str | None
    page_number: int | None
    referenced: bool


@dataclass(frozen=True, slots=True)
class BuildCitationsResponse:
    citations: list[CitationResult]
    grounding_score: float
