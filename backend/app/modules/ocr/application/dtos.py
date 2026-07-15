"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SubmitOCRJobRequest:
    actor_id: UUID
    tenant_id: UUID | None
    file_content: bytes
    file_name: str
    declared_content_type: str
    hint_subject: str | None = None
    question_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class RegionSummary:
    id: UUID
    page_number: int
    region_type: str
    text: str | None
    bounding_box: tuple[float, float, float, float]
    confidence: Decimal
    reading_order: int
    engine_used: str


@dataclass(frozen=True, slots=True)
class OCRJobSummary:
    id: UUID
    status: str
    source_file_type: str
    source_file_size_bytes: int
    hint_subject: str | None
    overall_confidence: Decimal | None
    language_detected: str | None
    engine_used: list[str]
    warnings: list[str]
    retry_count: int
    pages_total: int | None
    pages_completed: int
    is_cancelled: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class OCRJobDetail:
    job: OCRJobSummary
    full_text: str | None
    regions: list[RegionSummary] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ListOCRJobsRequest:
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool
    status: str | None = None
    limit: int = 20
    cursor: UUID | None = None


@dataclass(frozen=True, slots=True)
class GetOCRJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
    can_view_any: bool


@dataclass(frozen=True, slots=True)
class CancelOCRJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True, slots=True)
class RetryOCRJobRequest:
    job_id: UUID
    actor_id: UUID
    tenant_id: UUID | None
