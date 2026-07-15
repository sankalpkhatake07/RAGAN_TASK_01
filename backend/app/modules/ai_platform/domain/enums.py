"""AI Platform domain enums."""

from enum import StrEnum


class RolloutStatus(StrEnum):
    """Lifecycle state of a registered model version or prompt version
    (`AI_PLATFORM.md` §1/§2).

    Rollout only ever moves forward: `SHADOW` (receives traffic copies,
    not shown to users) → `CANARY` (a small, flag-gated slice of real
    traffic) → `ACTIVE` (fully live) → `DEPRECATED` (retained only to
    reproduce historical answers, excluded from new routing/resolution).
    A candidate can also be rejected straight from `CANARY` to
    `DEPRECATED` without ever reaching `ACTIVE`.
    """

    SHADOW = "shadow"
    CANARY = "canary"
    ACTIVE = "active"
    DEPRECATED = "deprecated"


class AuditAction(StrEnum):
    """Every auditable AI Platform admin action (SECURITY.md §7), mirroring
    `app.modules.identity.domain.enums.AuditAction`'s stable, append-only
    convention — a value is never renamed or removed once shipped."""

    MODEL_REGISTERED = "ai_platform.model_registered"
    MODEL_VERSION_REGISTERED = "ai_platform.model_version_registered"
    MODEL_VERSION_PROMOTED = "ai_platform.model_version_promoted"
    PROMPT_TEMPLATE_REGISTERED = "ai_platform.prompt_template_registered"
    PROMPT_TEMPLATE_UPDATED = "ai_platform.prompt_template_updated"
    PROMPT_TEMPLATE_DELETED = "ai_platform.prompt_template_deleted"
    PROMPT_VERSION_REGISTERED = "ai_platform.prompt_version_registered"
    PROMPT_VERSION_PROMOTED = "ai_platform.prompt_version_promoted"
    PROMPT_VERSION_APPROVED = "ai_platform.prompt_version_approved"
    PROMPT_VERSION_REJECTED = "ai_platform.prompt_version_rejected"
    PROMPT_VERSION_ROLLED_BACK = "ai_platform.prompt_version_rolled_back"


class PromptCategory(StrEnum):
    """Milestone 10's Prompt Types — closes `AI_PLATFORM.md` §2's
    documented-but-never-implemented categorization gap."""

    QUESTION_ANSWERING = "question_answering"
    OCR_CLEANUP = "ocr_cleanup"
    CLASSIFICATION = "classification"
    RETRIEVAL = "retrieval"
    SUMMARIZATION = "summarization"
    CITATION = "citation"
    DIAGRAM = "diagram"
    MEMORY = "memory"
    EVALUATION = "evaluation"


class ApprovalStatus(StrEnum):
    """A `PromptVersion`'s Approval Workflow state — promoting to
    `active` requires `APPROVED` (see `PromptVersion.promote`)."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
