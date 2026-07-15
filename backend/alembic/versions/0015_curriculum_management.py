"""Curriculum Management: Subject/Chapter/Topic + Content Approval
(Milestone 12, Phase 3, Admin Features).

Revision ID: 0015_curriculum_management
Revises: 0014_knowledge_base
Create Date: Milestone 12

Creates `curriculum_nodes` — one hierarchical table backing Subject
Management/Chapter Management/Topic Management (a deliberate, flagged
scope decision to model all three as one entity with a `node_type`
discriminator rather than three separate modules — see `curriculum.
domain.enums.CurriculumNodeType`'s docstring). Content Approval's read
side (`GET /admin/content-approval/flagged-feedback`) reuses the
existing `question_feedback` table (Milestone 12 Phase 1) — no new table
for it. No `roles.permissions` change here — `curriculum:taxonomy:manage`
was already granted to `content_admin`/`platform_admin` by migration
`0014` (documented there as a deliberate one-migration grant for both
Phase 2's and this phase's admin capabilities).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_curriculum_management"
down_revision: str | None = "0014_knowledge_base"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "curriculum_nodes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("node_type", sa.String(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_curriculum_nodes_parent_id", "curriculum_nodes", ["parent_id"])
    op.create_index(
        "ix_curriculum_nodes_tenant_id_node_type", "curriculum_nodes", ["tenant_id", "node_type"]
    )


def downgrade() -> None:
    op.drop_index("ix_curriculum_nodes_tenant_id_node_type", table_name="curriculum_nodes")
    op.drop_index("ix_curriculum_nodes_parent_id", table_name="curriculum_nodes")
    op.drop_table("curriculum_nodes")
