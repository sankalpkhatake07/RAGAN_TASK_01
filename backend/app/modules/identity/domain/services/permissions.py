"""The permission registry and role hierarchy.

This is the single source of truth for what each seeded role can do — the
Alembic migration that seeds `roles.permissions` imports `ROLE_PERMISSIONS`
directly from here rather than duplicating the data, so the database seed
and the application's authorization checks can never drift apart.

Only permissions actually enforced somewhere in a shipped milestone are
defined — no speculative permissions for modules that don't exist yet
(OCR/RAG/etc. define their own permissions when they're built). Every
addition here that changes an already-deployed role's permission set also
requires an `UPDATE roles SET permissions = ...` in that milestone's
migration (see `alembic/versions/0002_ai_platform_feature_flags.py`) —
`ROLE_PERMISSIONS` is only what the *current* code source computes; rows
seeded by an earlier migration are a point-in-time snapshot that does not
update itself.
"""

from typing import Final

from app.modules.identity.domain.enums import RoleName


class Permission:
    """Permission string constants, namespaced `<module>:<resource>:<action>`."""

    IAM_ROLES_MANAGE: Final = "iam:roles:manage"
    # Milestone 3 (AI Platform & Feature Flag Foundations):
    AI_PLATFORM_MANAGE: Final = "ai_platform:registry:manage"
    FEATURE_FLAGS_MANAGE: Final = "feature_flags:manage"
    # Milestone 4 (OCR Processing Engine): OCR job access is
    # ownership-based by default (API_SPEC.md §3 — a user reads their own
    # jobs with no extra permission check); this is the one elevated-read
    # exception, matching that section's "owner or support role" auth
    # column, mirroring the existing read-only support-agent pattern
    # already established for sessions (Milestone 2).
    OCR_JOBS_VIEW_ANY: Final = "ocr:jobs:view_any"
    # Milestone 5 (Document Processing & Intelligent Chunking Pipeline):
    # same ownership-based-by-default / elevated-read-exception pattern
    # as `OCR_JOBS_VIEW_ANY` above.
    CHUNKING_JOBS_VIEW_ANY: Final = "chunking:jobs:view_any"
    # Milestone 6 (Embedding Generation & Vector Database Indexing): same
    # ownership-based-by-default / elevated-read-exception pattern.
    EMBEDDING_JOBS_VIEW_ANY: Final = "embedding:jobs:view_any"
    # Milestone 7 (Enterprise Hybrid Retrieval Engine): same
    # ownership-based-by-default / elevated-read-exception pattern,
    # applied to `GET /retrieval/debug/{search_query_id}`.
    RETRIEVAL_DEBUG_VIEW_ANY: Final = "retrieval:debug:view_any"
    # Milestone 8 (LangGraph AI Workflow Orchestration Engine): same
    # ownership-based-by-default / elevated-read-exception pattern,
    # applied to `GET /workflow/executions/{id}` for an execution the
    # requester doesn't own.
    WORKFLOW_EXECUTIONS_VIEW_ANY: Final = "workflow:executions:view_any"
    # Milestone 9 (Enterprise Multi-LLM Gateway): gates the cost/usage
    # history and stats endpoints — request logs carry cost/token data
    # across every tenant, so this is an elevated permission (not the
    # ownership-based-by-default pattern every prior module used, since
    # there's no single "owner" of a gateway-wide cost rollup).
    LLM_GATEWAY_VIEW_ANY: Final = "llm_gateway:requests:view_any"
    # Milestone 10 (Prompt Registry & Prompt Management Platform): gates
    # approve/reject specifically — separate from `AI_PLATFORM_MANAGE`
    # (which continues to gate template/version CRUD and promotion) so
    # the person authoring a prompt version isn't necessarily the one
    # who approves it for production (separation of duties).
    PROMPT_APPROVE: Final = "ai_platform:prompts:approve"
    # Milestone 12 (Student & Admin Platform): Question Orchestration is
    # ownership-based-by-default (a student asks/reads/bookmarks/
    # favorites/gives-feedback-on their own questions with no extra
    # permission check) — same elevated-read-exception pattern as every
    # prior job-shaped module, for admin/support cross-user visibility
    # (Content Approval, Analytics).
    QUESTIONS_VIEW_ANY: Final = "questions:view_any"
    # Milestone 12: Document Upload/Versioning and Curriculum Management
    # (Subject/Chapter/Topic + Content Approval) are content-authoring
    # concerns, granted to `content_admin` alongside `PROMPT_APPROVE`
    # rather than `AI_PLATFORM_MANAGE` (which is registry/model concerns).
    KNOWLEDGE_BASE_MANAGE: Final = "knowledge_base:documents:manage"
    CURRICULUM_MANAGE: Final = "curriculum:taxonomy:manage"


# Base permission sets per role, before hierarchy inheritance is applied.
# Empty for every role except `platform_admin` because only that role has
# enforced permissions so far; as future modules add their own
# permissions, they extend these sets here, and every role above them in
# the hierarchy below picks the addition up automatically.
_BASE_PERMISSIONS: Final[dict[RoleName, frozenset[str]]] = {
    RoleName.GUEST: frozenset(),
    RoleName.STUDENT: frozenset(),
    RoleName.SUPPORT_AGENT: frozenset(
        {
            Permission.OCR_JOBS_VIEW_ANY,
            Permission.CHUNKING_JOBS_VIEW_ANY,
            Permission.EMBEDDING_JOBS_VIEW_ANY,
            Permission.RETRIEVAL_DEBUG_VIEW_ANY,
            Permission.WORKFLOW_EXECUTIONS_VIEW_ANY,
            Permission.LLM_GATEWAY_VIEW_ANY,
            Permission.QUESTIONS_VIEW_ANY,
        }
    ),
    RoleName.CONTENT_ADMIN: frozenset(
        {
            Permission.PROMPT_APPROVE,
            Permission.KNOWLEDGE_BASE_MANAGE,
            Permission.CURRICULUM_MANAGE,
            Permission.QUESTIONS_VIEW_ANY,
        }
    ),
    RoleName.SYSTEM_WORKER: frozenset(),
    RoleName.PLATFORM_ADMIN: frozenset(
        {
            Permission.IAM_ROLES_MANAGE,
            Permission.AI_PLATFORM_MANAGE,
            Permission.FEATURE_FLAGS_MANAGE,
        }
    ),
}

# Role hierarchy expressed as explicit inheritance edges (a DAG, not a
# strict total order — `system_worker` is a separate trust axis, not
# "below" or "above" the human-facing admin roles, so it inherits nothing
# and grants nothing to anything else). `platform_admin` is documented
# (SRS.md Actors) as having the broadest human-operator scope, so it
# inherits from every other human-facing role.
_INHERITS_FROM: Final[dict[RoleName, tuple[RoleName, ...]]] = {
    RoleName.GUEST: (),
    RoleName.STUDENT: (),
    RoleName.SUPPORT_AGENT: (),
    RoleName.CONTENT_ADMIN: (),
    RoleName.SYSTEM_WORKER: (),
    RoleName.PLATFORM_ADMIN: (RoleName.SUPPORT_AGENT, RoleName.CONTENT_ADMIN),
}


def _resolve_permissions(role: RoleName) -> frozenset[str]:
    resolved = set(_BASE_PERMISSIONS[role])
    for parent in _INHERITS_FROM[role]:
        resolved |= _resolve_permissions(parent)
    return frozenset(resolved)


ROLE_PERMISSIONS: Final[dict[RoleName, frozenset[str]]] = {
    role: _resolve_permissions(role) for role in RoleName
}


def permissions_for_roles(role_names: frozenset[str]) -> frozenset[str]:
    """Resolve the union of permissions granted by a set of role names.

    Unknown role names are ignored rather than raising — a user's role
    assignment referencing a role that's since been deleted degrades to
    "no extra permission from that name" instead of breaking authorization
    entirely.
    """

    resolved: set[str] = set()
    for name in role_names:
        try:
            resolved |= ROLE_PERMISSIONS[RoleName(name)]
        except ValueError:
            continue
    return frozenset(resolved)
