"""Prompt Registry & Prompt Management Platform (Milestone 10).

Revision ID: 0010_prompt_registry_platform
Revises: 0009_llm_gateway
Create Date: Milestone 10

Extends `prompt_templates` (`category`, `target_capability_tags`) and
`prompt_versions` (`approval_status`/`approved_by`/`approved_at`),
drops `prompt_versions.required_variables` (superseded by the new
`prompt_variables` table, the sole source of truth going forward — a
real schema simplification inside an actively-evolving module with no
production data to migrate, not a shim kept "for compatibility"), and
creates `prompt_variables` + `prompt_audit` (2 new tables). Updates the
`content_admin` row (its first-ever non-empty permission grant) and the
`platform_admin` row (inherits it) to add `ai_platform:prompts:approve`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0010_prompt_registry_platform"
down_revision: str | None = "0009_llm_gateway"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRE_MILESTONE_10_CONTENT_ADMIN_PERMISSIONS: list[str] = []
_PRE_MILESTONE_10_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "feature_flags:manage",
    "iam:roles:manage",
    "llm_gateway:requests:view_any",
    "ocr:jobs:view_any",
    "retrieval:debug:view_any",
    "workflow:executions:view_any",
]


def upgrade() -> None:
    op.add_column(
        "prompt_templates",
        sa.Column("category", sa.String(), nullable=False, server_default="question_answering"),
    )
    op.add_column(
        "prompt_templates",
        sa.Column("target_capability_tags", sa.JSON(), nullable=False, server_default="[]"),
    )

    op.add_column(
        "prompt_versions",
        sa.Column("approval_status", sa.String(), nullable=False, server_default="pending"),
    )
    op.add_column("prompt_versions", sa.Column("approved_by", sa.Uuid(), nullable=True))
    op.add_column(
        "prompt_versions", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.drop_column("prompt_versions", "required_variables")

    op.create_table(
        "prompt_variables",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "prompt_version_id",
            sa.Uuid(),
            sa.ForeignKey("prompt_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("default_value", sa.String(), nullable=True),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "prompt_version_id", "name", name="uq_prompt_variables_prompt_version_id_name"
        ),
    )

    op.create_table(
        "prompt_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "template_id",
            sa.Uuid(),
            sa.ForeignKey("prompt_templates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("previous_status", sa.String(), nullable=True),
        sa.Column("new_status", sa.String(), nullable=True),
        sa.Column("diff", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_prompt_audit_template_id_created_at", "prompt_audit", ["template_id", "created_at"]
    )

    _update_role_permissions(
        RoleName.CONTENT_ADMIN, sorted(ROLE_PERMISSIONS[RoleName.CONTENT_ADMIN])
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
        RoleName.CONTENT_ADMIN, sorted(_PRE_MILESTONE_10_CONTENT_ADMIN_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_10_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_prompt_audit_template_id_created_at", table_name="prompt_audit")
    op.drop_table("prompt_audit")
    op.drop_table("prompt_variables")

    op.add_column(
        "prompt_versions",
        sa.Column("required_variables", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.drop_column("prompt_versions", "approved_at")
    op.drop_column("prompt_versions", "approved_by")
    op.drop_column("prompt_versions", "approval_status")

    op.drop_column("prompt_templates", "target_capability_tags")
    op.drop_column("prompt_templates", "category")
