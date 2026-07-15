"""Question Orchestration: Ask Doubt, Uploads, History, Bookmarks,
Favorites, Feedback, Search (Milestone 12, Phase 1).

Revision ID: 0012_question_orchestration
Revises: 0011_ai_intelligence_layer
Create Date: Milestone 12

Creates `questions` and `question_feedback` — the first tables owned by
`app.modules.questions`, the module that finally wires OCR, Retrieval,
Memory, and Answer Generation into a real student-facing capability.
Updates `support_agent`/`platform_admin` to add `questions:view_any`,
mirroring every prior job-shaped module's elevated-read-exception grant.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0012_question_orchestration"
down_revision: str | None = "0011_ai_intelligence_layer"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRE_MILESTONE_12_SUPPORT_AGENT_PERMISSIONS: list[str] = [
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "llm_gateway:requests:view_any",
    "ocr:jobs:view_any",
    "retrieval:debug:view_any",
    "workflow:executions:view_any",
]
_PRE_MILESTONE_12_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:prompts:approve",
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
    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("question_text", sa.String(), nullable=True),
        sa.Column("source_ocr_job_id", sa.Uuid(), nullable=True),
        sa.Column("answer_id", sa.Uuid(), nullable=True),
        sa.Column("is_bookmarked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_favorited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_questions_user_id_created_at", "questions", ["user_id", "created_at"])
    op.create_index("ix_questions_conversation_id", "questions", ["conversation_id"])

    op.create_table(
        "question_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("sentiment", sa.String(), nullable=False),
        sa.Column("comment", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_question_feedback_question_id", "question_feedback", ["question_id"])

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
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_12_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_12_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_question_feedback_question_id", table_name="question_feedback")
    op.drop_table("question_feedback")

    op.drop_index("ix_questions_conversation_id", table_name="questions")
    op.drop_index("ix_questions_user_id_created_at", table_name="questions")
    op.drop_table("questions")
