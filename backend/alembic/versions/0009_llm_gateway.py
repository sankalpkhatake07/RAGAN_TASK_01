"""Enterprise Multi-LLM Gateway (Milestone 9).

Revision ID: 0009_llm_gateway
Revises: 0008_workflow_orchestration
Create Date: Milestone 9

Creates `llm_requests` (Cost Tracking + Token Accounting + Latency
Tracking) — one row per logical generation/stream call, regardless of
how many fallback attempts it took internally — and updates the
`support_agent`/`platform_admin` rows' `roles.permissions` in place to
add `llm_gateway:requests:view_any`, mirroring `0008`'s pattern for
`workflow:executions:view_any`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0009_llm_gateway"
down_revision: str | None = "0008_workflow_orchestration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRE_MILESTONE_9_SUPPORT_AGENT_PERMISSIONS: list[str] = [
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "ocr:jobs:view_any",
    "retrieval:debug:view_any",
    "workflow:executions:view_any",
]
_PRE_MILESTONE_9_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "feature_flags:manage",
    "iam:roles:manage",
    "ocr:jobs:view_any",
    "retrieval:debug:view_any",
    "workflow:executions:view_any",
]


def upgrade() -> None:
    op.create_table(
        "llm_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("model_version_id", sa.Uuid(), nullable=True),
        sa.Column("prompt_version_id", sa.Uuid(), nullable=True),
        sa.Column("answer_id", sa.Uuid(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("tokens_estimated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cost_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("fallback_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_llm_requests_provider_created_at", "llm_requests", ["provider", "created_at"]
    )
    op.create_index(
        "ix_llm_requests_model_model_version_id", "llm_requests", ["model", "model_version_id"]
    )
    op.create_index(
        "ix_llm_requests_tenant_id_created_at", "llm_requests", ["tenant_id", "created_at"]
    )

    _update_role_permissions(
        RoleName.SUPPORT_AGENT, sorted(ROLE_PERMISSIONS[RoleName.SUPPORT_AGENT])
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(ROLE_PERMISSIONS[RoleName.PLATFORM_ADMIN])
    )


def _update_role_permissions(role_name: RoleName, permissions: list[str]) -> None:
    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("permissions", sa.JSON()),
    )
    op.execute(
        roles_table.update()
        .where(roles_table.c.name == role_name.value)
        .values(permissions=permissions)
    )


def downgrade() -> None:
    _update_role_permissions(
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_9_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_9_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_llm_requests_tenant_id_created_at", table_name="llm_requests")
    op.drop_index("ix_llm_requests_model_model_version_id", table_name="llm_requests")
    op.drop_index("ix_llm_requests_provider_created_at", table_name="llm_requests")
    op.drop_table("llm_requests")
