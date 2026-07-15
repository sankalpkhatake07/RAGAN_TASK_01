"""Embedding Generation & Vector Database Indexing (Milestone 6).

Revision ID: 0005_embedding_generation
Revises: 0004_document_chunking
Create Date: Milestone 6

Creates the three tables the design explanation assigns to the embedding
module — `embedding_versions`, `embedding_jobs`, `embeddings` — and
updates the `support_agent`/`platform_admin` rows' `roles.permissions` in
place to add `embedding:jobs:view_any`, mirroring `0004`'s pattern for
`chunking:jobs:view_any`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0005_embedding_generation"
down_revision: str | None = "0004_document_chunking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The exact permission sets as seeded by 0004 (before this migration's
# addition) — hardcoded here, not derived from current source, so
# `downgrade()` is self-contained.
_PRE_MILESTONE_6_SUPPORT_AGENT_PERMISSIONS: list[str] = [
    "chunking:jobs:view_any",
    "ocr:jobs:view_any",
]
_PRE_MILESTONE_6_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "chunking:jobs:view_any",
    "feature_flags:manage",
    "iam:roles:manage",
    "ocr:jobs:view_any",
]


def upgrade() -> None:
    op.create_table(
        "embedding_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model_name", sa.String(), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_embedding_versions_is_active", "embedding_versions", ["is_active"])

    op.create_table(
        "embedding_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("processing_job_id", sa.Uuid(), nullable=False),
        sa.Column(
            "embedding_version_id",
            sa.Uuid(),
            sa.ForeignKey("embedding_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(), nullable=False, server_default="queued"),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedded_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("error_message", sa.String(), nullable=True),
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
        "ix_embedding_jobs_created_by_status", "embedding_jobs", ["created_by", "status"]
    )
    op.create_index("ix_embedding_jobs_processing_job_id", "embedding_jobs", ["processing_job_id"])

    op.create_table(
        "embeddings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column(
            "embedding_job_id",
            sa.Uuid(),
            sa.ForeignKey("embedding_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "embedding_version_id",
            sa.Uuid(),
            sa.ForeignKey("embedding_versions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("qdrant_point_id", sa.Uuid(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("vector_checksum", sa.String(), nullable=False),
        sa.Column("vector_dimension", sa.Integer(), nullable=False),
        sa.Column("vector_norm", sa.Float(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "chunk_id", "embedding_version_id", name="uq_embeddings_chunk_id_version_id"
        ),
    )
    op.create_index(
        "ix_embeddings_content_hash_version_id",
        "embeddings",
        ["content_hash", "embedding_version_id"],
    )
    op.create_index("ix_embeddings_embedding_job_id", "embeddings", ["embedding_job_id"])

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
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_6_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_6_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_embeddings_embedding_job_id", table_name="embeddings")
    op.drop_index("ix_embeddings_content_hash_version_id", table_name="embeddings")
    op.drop_table("embeddings")
    op.drop_index("ix_embedding_jobs_processing_job_id", table_name="embedding_jobs")
    op.drop_index("ix_embedding_jobs_created_by_status", table_name="embedding_jobs")
    op.drop_table("embedding_jobs")
    op.drop_index("ix_embedding_versions_is_active", table_name="embedding_versions")
    op.drop_table("embedding_versions")
