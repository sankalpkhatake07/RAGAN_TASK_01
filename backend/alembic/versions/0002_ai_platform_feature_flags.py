"""AI Platform (Model/Prompt Registry) and Feature Flags (Milestone 3).

Revision ID: 0002_ai_platform_feature_flags
Revises: 0001_identity_and_access
Create Date: Milestone 3

Creates the six tables `AI_PLATFORM.md` §1/§2 and `ARCHITECTURE.md` §14
assign to the AI Platform and Feature Flags modules, and updates the
`platform_admin` row's `roles.permissions` in place to include the two new
permissions (`ai_platform:registry:manage`, `feature_flags:manage`) added
to `app.modules.identity.domain.services.permissions.ROLE_PERMISSIONS` in
this same milestone — `0001`'s seed was a point-in-time snapshot and does
not update itself when the Python source it was seeded from changes, so
every later milestone that grants an existing role a new permission must
carry its own `UPDATE roles ...` step (see that module's updated
docstring for the same note).

No change to `audit_logs`: this milestone relocates the Python module that
owns `AuditLogEntry`/`AuditLogRepositoryPort`/`AuditLogRepository` from
`app.modules.identity` to `app.domain`/`app.infrastructure.db`, but the
table itself — name, columns, indexes — is unchanged.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0002_ai_platform_feature_flags"
down_revision: str | None = "0001_identity_and_access"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The exact `platform_admin` permission set as seeded by 0001 (before this
# migration's addition) — hardcoded here, not derived from current source,
# so `downgrade()` is self-contained and correct regardless of what the
# Python permission registry looks like at the time downgrade runs.
_PRE_MILESTONE_3_PLATFORM_ADMIN_PERMISSIONS: list[str] = ["iam:roles:manage"]


def upgrade() -> None:
    op.create_table(
        "models",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("capability_tags", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("name", "provider", name="uq_models_name_provider"),
    )

    op.create_table(
        "model_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "model_id", sa.Uuid(), sa.ForeignKey("models.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("version_label", sa.String(), nullable=False),
        sa.Column("cost_per_1k_tokens", sa.Numeric(12, 6), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="shadow"),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("model_id", "version_label", name="uq_model_versions_model_id_label"),
    )

    op.create_table(
        "prompt_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("key", name="uq_prompt_templates_key"),
    )

    op.create_table(
        "prompt_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "template_id",
            sa.Uuid(),
            sa.ForeignKey("prompt_templates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_label", sa.String(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("required_variables", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(), nullable=False, server_default="shadow"),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "template_id", "version_label", name="uq_prompt_versions_template_id_label"
        ),
    )

    op.create_table(
        "feature_flags",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("default_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("key", name="uq_feature_flags_key"),
    )

    op.create_table(
        "feature_flag_assignments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "flag_id",
            sa.Uuid(),
            sa.ForeignKey("feature_flags.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("targeting_key", sa.String(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("flag_id", "targeting_key", name="uq_flag_assignments_flag_id_key"),
    )
    op.create_index("ix_flag_assignments_flag_id", "feature_flag_assignments", ["flag_id"])

    _update_platform_admin_permissions(sorted(ROLE_PERMISSIONS[RoleName.PLATFORM_ADMIN]))


def _update_platform_admin_permissions(permissions: list[str]) -> None:
    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("permissions", sa.JSON()),
    )
    op.execute(
        roles_table.update()
        .where(roles_table.c.name == RoleName.PLATFORM_ADMIN.value)
        .values(permissions=permissions)
    )


def downgrade() -> None:
    _update_platform_admin_permissions(sorted(_PRE_MILESTONE_3_PLATFORM_ADMIN_PERMISSIONS))

    op.drop_index("ix_flag_assignments_flag_id", table_name="feature_flag_assignments")
    op.drop_table("feature_flag_assignments")
    op.drop_table("feature_flags")
    op.drop_table("prompt_versions")
    op.drop_table("prompt_templates")
    op.drop_table("model_versions")
    op.drop_table("models")
