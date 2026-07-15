"""Shared, domain-agnostic enums reused across future business modules.

Only structural enums live here — enums tied to a specific business
concept (e.g., feedback sentiment, user roles) belong to the module that
owns that concept once it's implemented, not to this foundation layer.
"""

from enum import StrEnum


class SortDirection(StrEnum):
    """Direction for a `sort=field` query parameter (API_SPEC.md §1)."""

    ASCENDING = "asc"
    DESCENDING = "desc"


class ProcessingStatus(StrEnum):
    """Generic lifecycle status for an asynchronously-processed job.

    Reused by future async-job-shaped aggregates (OCR jobs, questions,
    answers — DATABASE.md §2) rather than each redefining the same states
    independently. `DEGRADED` (Milestone 4, OCR) means the job completed
    but with a quality caveat (e.g., every engine fallback exhausted for
    some region) — distinct from `COMPLETED` (fully successful) and
    `FAILED` (no usable output at all); a consumer must decide whether a
    degraded result is acceptable, rather than the pipeline silently
    downgrading it to either extreme.
    """

    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    DEGRADED = "degraded"
    FAILED = "failed"
