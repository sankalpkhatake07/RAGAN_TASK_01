"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AssignmentSummary:
    targeting_key: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class FeatureFlagSummary:
    id: UUID
    key: str
    description: str
    default_enabled: bool
    assignments: list[AssignmentSummary]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class UpsertFeatureFlagRequest:
    actor_id: UUID
    key: str
    description: str
    default_enabled: bool = False


@dataclass(frozen=True, slots=True)
class SetFlagAssignmentRequest:
    actor_id: UUID
    key: str
    targeting_key: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class RemoveFlagAssignmentRequest:
    actor_id: UUID
    key: str
    targeting_key: str
