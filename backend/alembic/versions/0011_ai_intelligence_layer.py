"""AI Intelligence Layer: Conversation Memory + Answer Generation
(Milestone 11).

Revision ID: 0011_ai_intelligence_layer
Revises: 0010_prompt_registry_platform
Create Date: Milestone 11

Creates `memory_items` (Conversation Memory — reserved in `DATABASE.md`
since Milestone 0, implemented here for the first time) and `answers`
(Answer Generation — the first real FK target for the `llm_requests.
answer_id` forward-compatible placeholder Milestone 9 left nullable and
FK-less). No `roles.permissions` changes — this milestone adds no API
surface (`Do NOT: Student APIs, Admin APIs` per the milestone brief), so
no new permission is needed.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_ai_intelligence_layer"
down_revision: str | None = "0010_prompt_registry_platform"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "memory_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("memory_type", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=True),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("importance_score", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("vector_ref", sa.String(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_memory_items_conversation_id_sequence",
        "memory_items",
        ["conversation_id", "sequence_number"],
    )
    op.create_index(
        "ix_memory_items_user_id_memory_type", "memory_items", ["user_id", "memory_type"]
    )
    op.create_index("ix_memory_items_expires_at", "memory_items", ["expires_at"])

    op.create_table(
        "answers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("question_text", sa.String(), nullable=False),
        sa.Column("answer_text", sa.String(), nullable=False),
        sa.Column("formatted_markdown", sa.String(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("grounding_score", sa.Float(), nullable=False),
        sa.Column("guardrail_flags", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("guardrail_passed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("model_version_id", sa.Uuid(), nullable=True),
        sa.Column("prompt_version_id", sa.Uuid(), nullable=True),
        sa.Column("llm_request_log_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_answers_conversation_id_created_at", "answers", ["conversation_id", "created_at"]
    )
    op.create_index("ix_answers_user_id", "answers", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_answers_user_id", table_name="answers")
    op.drop_index("ix_answers_conversation_id_created_at", table_name="answers")
    op.drop_table("answers")

    op.drop_index("ix_memory_items_expires_at", table_name="memory_items")
    op.drop_index("ix_memory_items_user_id_memory_type", table_name="memory_items")
    op.drop_index("ix_memory_items_conversation_id_sequence", table_name="memory_items")
    op.drop_table("memory_items")
