"""Application-layer request/response DTOs.

Plain dataclasses (CODING_STANDARDS.md §11) — Pydantic API schemas map to
and from these at the API boundary, never the other way around.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from app.modules.ai_platform.domain.enums import ApprovalStatus, PromptCategory, RolloutStatus


@dataclass(frozen=True, slots=True)
class RegisterModelRequest:
    actor_id: UUID
    name: str
    provider: str
    capability_tags: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class ModelSummary:
    id: UUID
    name: str
    provider: str
    capability_tags: frozenset[str]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RegisterModelVersionRequest:
    actor_id: UUID
    model_id: UUID
    version_label: str
    cost_per_1k_tokens: Decimal


@dataclass(frozen=True, slots=True)
class PromoteModelVersionRequest:
    actor_id: UUID
    model_id: UUID
    version_id: UUID
    target_status: RolloutStatus


@dataclass(frozen=True, slots=True)
class ModelVersionSummary:
    id: UUID
    model_id: UUID
    version_label: str
    cost_per_1k_tokens: Decimal
    status: RolloutStatus
    promoted_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ResolveActiveModelRequest:
    capability_tag: str


@dataclass(frozen=True, slots=True)
class ResolvedModel:
    """A composite of `AIModel` + `ModelVersion` fields — Milestone 8's
    `llm_router` node needs `name`/`provider` (on `AIModel`) alongside
    `version_label`/`cost_per_1k_tokens` (on `ModelVersion`) in one
    result, which neither `ModelSummary` nor `ModelVersionSummary` alone
    provides."""

    model_id: UUID
    model_version_id: UUID
    name: str
    provider: str
    version_label: str
    cost_per_1k_tokens: Decimal


@dataclass(frozen=True, slots=True)
class VariableSpec:
    """One declared template variable — Milestone 10's `prompt_variables`
    source of truth, superseding the old flat `required_variables` set."""

    name: str
    is_required: bool = True
    default_value: str | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True)
class RegisterPromptTemplateRequest:
    actor_id: UUID
    key: str
    description: str
    category: PromptCategory = PromptCategory.QUESTION_ANSWERING
    target_capability_tags: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class UpdatePromptTemplateRequest:
    """Changes the template's own metadata only — a version's `body` is
    always immutable once registered; body changes go through a new
    `PromptVersion`, never an in-place edit."""

    actor_id: UUID
    template_id: UUID
    description: str | None = None
    category: PromptCategory | None = None
    target_capability_tags: frozenset[str] | None = None


@dataclass(frozen=True, slots=True)
class DeletePromptTemplateRequest:
    actor_id: UUID
    template_id: UUID


@dataclass(frozen=True, slots=True)
class PromptTemplateSummary:
    id: UUID
    key: str
    description: str
    category: PromptCategory
    target_capability_tags: frozenset[str]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RegisterPromptVersionRequest:
    actor_id: UUID
    template_id: UUID
    version_label: str
    body: str
    variables: tuple[VariableSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class PromotePromptVersionRequest:
    actor_id: UUID
    template_id: UUID
    version_id: UUID
    target_status: RolloutStatus


@dataclass(frozen=True, slots=True)
class ApprovePromptVersionRequest:
    actor_id: UUID
    template_id: UUID
    version_id: UUID


@dataclass(frozen=True, slots=True)
class RejectPromptVersionRequest:
    actor_id: UUID
    template_id: UUID
    version_id: UUID


@dataclass(frozen=True, slots=True)
class RollbackPromptVersionRequest:
    """Rolls back to `version_id` — `version_id` must currently be
    `DEPRECATED`; whatever is currently `active` for the template is
    deprecated in the same transaction."""

    actor_id: UUID
    template_id: UUID
    version_id: UUID


@dataclass(frozen=True, slots=True)
class PromptVersionSummary:
    id: UUID
    template_id: UUID
    version_label: str
    body: str
    variables: tuple[VariableSpec, ...]
    status: RolloutStatus
    promoted_at: datetime | None
    approval_status: ApprovalStatus
    approved_by: UUID | None
    approved_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PreviewPromptVersionRequest:
    template_id: UUID
    version_id: UUID
    variables: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PreviewPromptVersionResponse:
    text: str
    missing_required: list[str]
    warnings: list[str]
    estimated_tokens: int


@dataclass(frozen=True, slots=True)
class DiffPromptVersionsRequest:
    template_id: UUID
    version_id: UUID
    against_version_id: UUID


@dataclass(frozen=True, slots=True)
class DiffPromptVersionsResponse:
    from_label: str
    to_label: str
    diff: str


@dataclass(frozen=True, slots=True)
class GetPromptHistoryRequest:
    template_id: UUID


@dataclass(frozen=True, slots=True)
class PromptAuditEntrySummary:
    id: UUID
    template_id: UUID
    version_id: UUID | None
    action: str
    actor_id: UUID
    previous_status: str | None
    new_status: str | None
    diff: str | None
    created_at: datetime
