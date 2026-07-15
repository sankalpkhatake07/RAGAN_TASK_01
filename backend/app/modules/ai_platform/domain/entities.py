"""AI Platform domain entities: the Model Registry and Prompt Registry
(`AI_PLATFORM.md` §1/§2).

Plain dataclasses extending `app.domain.base_entity.AggregateRoot`
(CODING_STANDARDS.md §11), matching the Identity module's convention.

`AIModel`/`PromptTemplate` are the named catalog entries (e.g. "gpt-4o"
from provider "openai", or the "rag_grounding" prompt); `ModelVersion`/
`PromptVersion` are their versioned, independently-rollout-tracked
entries. Multiple `ModelVersion`s can be simultaneously `active` (the
Multi-LLM Gateway, Milestone 9, routes/fails over across several active
providers); at most one `PromptVersion` per template can be `active` at a
time, enforced at the application layer (`PromoteModelOrPromptVersion`
use cases) since it requires sibling-row knowledge no single entity has.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from app.domain.base_entity import AggregateRoot, BaseEntity
from app.modules.ai_platform.domain.enums import ApprovalStatus, PromptCategory, RolloutStatus
from app.modules.ai_platform.domain.exceptions import (
    PromptVersionAlreadyDecidedError,
    PromptVersionNotApprovedError,
    PromptVersionNotRollbackableError,
)
from app.modules.ai_platform.domain.services.rollout_transitions import validate_transition
from app.shared.utils.datetime_utils import utc_now


@dataclass(kw_only=True)
class AIModel(AggregateRoot):
    """A named model catalog entry (e.g. `name="gpt-4o"`,
    `provider="openai"`) — the parent of one or more `ModelVersion`s."""

    name: str
    provider: str
    capability_tags: frozenset[str] = field(default_factory=frozenset)


@dataclass(kw_only=True)
class ModelVersion(AggregateRoot):
    """A single versioned, independently-rollout-tracked entry for an
    `AIModel` (`AI_PLATFORM.md` §1)."""

    model_id: UUID
    version_label: str
    cost_per_1k_tokens: Decimal
    status: RolloutStatus = RolloutStatus.SHADOW
    promoted_at: datetime | None = None

    def promote(self, target: RolloutStatus) -> None:
        """Advance this version's rollout status.

        Raises `IllegalRolloutTransitionError` for any transition not in
        the shared `shadow -> canary -> {active, deprecated}` /
        `active -> deprecated` lifecycle. No "only one active version"
        constraint here — see module docstring.
        """

        validate_transition(self.status, target)
        self.status = target
        self.promoted_at = utc_now()
        self.touch()


@dataclass(kw_only=True)
class PromptTemplate(AggregateRoot):
    """A named, versioned prompt artifact (e.g. `key="rag_grounding"`) —
    the parent of one or more `PromptVersion`s.

    `category`/`target_capability_tags` close `AI_PLATFORM.md` §2's
    documented-but-never-implemented gap (Milestone 10)."""

    key: str
    description: str
    category: PromptCategory = PromptCategory.QUESTION_ANSWERING
    target_capability_tags: frozenset[str] = field(default_factory=frozenset)


@dataclass(kw_only=True)
class PromptVariable(BaseEntity):
    """One variable a `PromptVersion`'s template body declares — the
    source of truth for Template Validation and Prompt Preview
    (Milestone 10), superseding the old flat `required_variables`
    JSON column. Persisted as a child row of its owning `PromptVersion`,
    not its own aggregate root (CODING_STANDARDS.md §14 — no dedicated
    repository port for this type)."""

    prompt_version_id: UUID
    name: str
    is_required: bool = True
    default_value: str | None = None
    description: str | None = None


@dataclass(kw_only=True)
class PromptVersion(AggregateRoot):
    """A single versioned, independently-rollout-tracked entry for a
    `PromptTemplate` (`AI_PLATFORM.md` §2)."""

    template_id: UUID
    version_label: str
    body: str
    variables: list[PromptVariable] = field(default_factory=list)
    status: RolloutStatus = RolloutStatus.SHADOW
    promoted_at: datetime | None = None
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    approved_by: UUID | None = None
    approved_at: datetime | None = None

    @property
    def required_variable_names(self) -> frozenset[str]:
        return frozenset(v.name for v in self.variables if v.is_required)

    @property
    def optional_variable_names(self) -> frozenset[str]:
        return frozenset(v.name for v in self.variables if not v.is_required)

    def promote(self, target: RolloutStatus) -> None:
        """Advance this version's rollout status.

        Raises `IllegalRolloutTransitionError` for any illegal transition
        (see `ModelVersion.promote`). Does **not** itself enforce "at most
        one active version per template" — that requires sibling-row
        knowledge and is enforced by the application-layer use case that
        calls this method, within the same transaction.

        Promoting to `ACTIVE` additionally requires `approval_status ==
        APPROVED` (Milestone 10's Approval Workflow) — raises
        `PromptVersionNotApprovedError` otherwise. No such gate applies
        to `CANARY`, matching real-world review-before-production practice.
        """

        if target == RolloutStatus.ACTIVE and self.approval_status != ApprovalStatus.APPROVED:
            raise PromptVersionNotApprovedError(
                f"Prompt version {self.id} must be approved before promotion to active"
            )
        validate_transition(self.status, target)
        self.status = target
        self.promoted_at = utc_now()
        self.touch()

    def approve(self, actor_id: UUID) -> None:
        if self.approval_status != ApprovalStatus.PENDING:
            raise PromptVersionAlreadyDecidedError(
                f"Prompt version {self.id} has already been {self.approval_status.value}"
            )
        self.approval_status = ApprovalStatus.APPROVED
        self.approved_by = actor_id
        self.approved_at = utc_now()
        self.touch()

    def reject(self, actor_id: UUID) -> None:
        if self.approval_status != ApprovalStatus.PENDING:
            raise PromptVersionAlreadyDecidedError(
                f"Prompt version {self.id} has already been {self.approval_status.value}"
            )
        self.approval_status = ApprovalStatus.REJECTED
        self.approved_by = actor_id
        self.approved_at = utc_now()
        self.touch()

    def rollback_activate(self) -> None:
        """The Rollback escape hatch (design explanation): reactivates a
        `DEPRECATED` version directly, bypassing the normal forward-only
        `shadow -> canary -> {active, deprecated}` graph. Scoped to
        `PromptVersion` only — `ModelVersion` gets no equivalent method.
        """

        if self.status != RolloutStatus.DEPRECATED:
            raise PromptVersionNotRollbackableError(
                f"Prompt version {self.id} must be deprecated to roll back to "
                f"(currently {self.status.value})"
            )
        self.status = RolloutStatus.ACTIVE
        self.promoted_at = utc_now()
        self.touch()


@dataclass(kw_only=True)
class PromptAuditEntry(AggregateRoot):
    """Structured, prompt-specific history — distinct from the
    platform-wide `audit_logs` table (Milestone 10's Prompt Diff/Version
    History requirements need structured before/after body diffs
    `audit_logs.metadata: dict[str, str]` was never shaped to carry).
    Both tables get a row for the same mutating action; they serve
    different consumers (security audit trail vs. prompt version
    history/rollback UI)."""

    template_id: UUID
    version_id: UUID | None = None
    action: str
    actor_id: UUID
    previous_status: str | None = None
    new_status: str | None = None
    diff: str | None = None
