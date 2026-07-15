"""Document Processing & Intelligent Chunking Pipeline (Milestone 5).

Revision ID: 0004_document_chunking
Revises: 0003_ocr_processing
Create Date: Milestone 5

Creates the four tables the design explanation assigns to the chunking
module — `processing_jobs`, `chunks`, `chunk_metadata`, `chunk_relations`
— and updates the `support_agent`/`platform_admin` rows' `roles.permissions`
in place to add `chunking:jobs:view_any`, mirroring `0003`'s pattern for
`ocr:jobs:view_any`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0004_document_chunking"
down_revision: str | None = "0003_ocr_processing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The exact permission sets as seeded by 0003 (before this migration's
# addition) — hardcoded here, not derived from current source, so
# `downgrade()` is self-contained.
_PRE_MILESTONE_5_SUPPORT_AGENT_PERMISSIONS: list[str] = ["ocr:jobs:view_any"]
_PRE_MILESTONE_5_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "feature_flags:manage",
    "iam:roles:manage",
    "ocr:jobs:view_any",
]


def upgrade() -> None:
    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("ocr_job_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="queued"),
        sa.Column("chunking_strategy", sa.String(), nullable=False, server_default="recursive"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("chunks_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Uuid(), nullable=False),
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
        "ix_processing_jobs_created_by_status", "processing_jobs", ["created_by", "status"]
    )
    op.create_index("ix_processing_jobs_ocr_job_id", "processing_jobs", ["ocr_job_id"])

    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "processing_job_id",
            sa.Uuid(),
            sa.ForeignKey("processing_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parent_chunk_id",
            sa.Uuid(),
            sa.ForeignKey("chunks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("document_sequence", sa.Integer(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("estimated_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_words", sa.Integer(), nullable=False),
        sa.Column("estimated_characters", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "processing_job_id", "sequence_number", name="uq_chunks_job_id_sequence_number"
        ),
    )
    op.create_index(
        "ix_chunks_processing_job_id_sequence", "chunks", ["processing_job_id", "sequence_number"]
    )
    op.create_index("ix_chunks_parent_chunk_id", "chunks", ["parent_chunk_id"])

    op.create_table(
        "chunk_metadata",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "chunk_id",
            sa.Uuid(),
            sa.ForeignKey("chunks.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("subject", sa.String(), nullable=True),
        sa.Column("chapter", sa.String(), nullable=True),
        sa.Column("topic", sa.String(), nullable=True),
        sa.Column("section", sa.String(), nullable=True),
        sa.Column("heading_level", sa.Integer(), nullable=True),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column("chunk_type", sa.String(), nullable=False, server_default="paragraph"),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("difficulty", sa.String(), nullable=True),
        sa.Column("curriculum", sa.String(), nullable=True),
        sa.Column("board", sa.String(), nullable=True),
        sa.Column("grade", sa.String(), nullable=True),
        sa.Column("source", sa.String(), nullable=False, server_default="ocr"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("processing_version", sa.Integer(), nullable=False),
        sa.Column("source_engine", sa.String(), nullable=True),
        sa.Column(
            "processing_timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "chunk_relations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "from_chunk_id",
            sa.Uuid(),
            sa.ForeignKey("chunks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "to_chunk_id", sa.Uuid(), sa.ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("relation_type", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "from_chunk_id", "to_chunk_id", "relation_type", name="uq_chunk_relations_from_to_type"
        ),
    )
    op.create_index("ix_chunk_relations_from_chunk_id", "chunk_relations", ["from_chunk_id"])
    op.create_index("ix_chunk_relations_to_chunk_id", "chunk_relations", ["to_chunk_id"])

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
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_5_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_5_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_chunk_relations_to_chunk_id", table_name="chunk_relations")
    op.drop_index("ix_chunk_relations_from_chunk_id", table_name="chunk_relations")
    op.drop_table("chunk_relations")
    op.drop_table("chunk_metadata")
    op.drop_index("ix_chunks_parent_chunk_id", table_name="chunks")
    op.drop_index("ix_chunks_processing_job_id_sequence", table_name="chunks")
    op.drop_table("chunks")
    op.drop_index("ix_processing_jobs_ocr_job_id", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_created_by_status", table_name="processing_jobs")
    op.drop_table("processing_jobs")
