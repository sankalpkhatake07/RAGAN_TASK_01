"""LangGraph AI Workflow Orchestration Engine (Milestone 8).

Revision ID: 0008_workflow_orchestration
Revises: 0007_retrieval_engine
Create Date: Milestone 8

Creates the two tables the design explanation assigns to the workflow
module — `workflow_executions`, `workflow_execution_steps` — and
updates the `support_agent`/`platform_admin` rows' `roles.permissions`
in place to add `workflow:executions:view_any`, mirroring `0007`'s
pattern for `retrieval:debug:view_any`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0008_workflow_orchestration"
down_revision: str | None = "0007_retrieval_engine"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRE_MILESTONE_8_SUPPORT_AGENT_PERMISSIONS: list[str] = [
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "ocr:jobs:view_any",
    "retrieval:debug:view_any",
]
_PRE_MILESTONE_8_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "feature_flags:manage",
    "iam:roles:manage",
    "ocr:jobs:view_any",
    "retrieval:debug:view_any",
]


def upgrade() -> None:
    op.create_table(
        "workflow_executions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("question", sa.String(), nullable=False),
        sa.Column("conversation_history", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("workflow_version", sa.Integer(), nullable=False),
        sa.Column("state_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("completed_nodes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_workflow_executions_created_by_created_at",
        "workflow_executions",
        ["created_by", "created_at"],
    )
    op.create_index("ix_workflow_executions_tenant_id", "workflow_executions", ["tenant_id"])

    op.create_table(
        "workflow_execution_steps",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "workflow_execution_id",
            sa.Uuid(),
            sa.ForeignKey("workflow_executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("node_name", sa.String(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("output_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_workflow_execution_steps_execution_id_sequence",
        "workflow_execution_steps",
        ["workflow_execution_id", "sequence_number"],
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
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_8_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_8_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index(
        "ix_workflow_execution_steps_execution_id_sequence",
        table_name="workflow_execution_steps",
    )
    op.drop_table("workflow_execution_steps")
    op.drop_index("ix_workflow_executions_tenant_id", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_created_by_created_at", table_name="workflow_executions")
    op.drop_table("workflow_executions")
