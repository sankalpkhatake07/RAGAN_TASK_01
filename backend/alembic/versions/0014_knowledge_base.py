"""Knowledge Base: Document Upload + Document Versioning (Milestone 12,
Admin Features).

Revision ID: 0014_knowledge_base
Revises: 0013_profile_and_settings
Create Date: Milestone 12

Creates `documents` — referenced by `RAG_DESIGN.md`/`DATABASE.md` since
Milestone 0 and by `chunking.ProcessingJob.document_id` (nullable/
FK-less) since Milestone 5, but never owned by any module until now.
Updates `content_admin` (and `platform_admin`, which inherits it) to add
`knowledge_base:documents:manage` and `curriculum:taxonomy:manage` (the
latter reserved for this milestone's Curriculum Management phase,
granted now so both admin capabilities ship in one coherent permission
update rather than two near-identical migrations).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0014_knowledge_base"
down_revision: str | None = "0013_profile_and_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRE_MILESTONE_12_PHASE_2_CONTENT_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:prompts:approve",
]
_PRE_MILESTONE_12_PHASE_2_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:prompts:approve",
    "ai_platform:registry:manage",
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "feature_flags:manage",
    "iam:roles:manage",
    "llm_gateway:requests:view_any",
    "ocr:jobs:view_any",
    "questions:view_any",
    "retrieval:debug:view_any",
    "workflow:executions:view_any",
]


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=True),
        sa.Column("grade_level", sa.String(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("source_ocr_job_id", sa.Uuid(), nullable=True),
        sa.Column("processing_job_id", sa.Uuid(), nullable=True),
        sa.Column("superseded_by_document_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_documents_tenant_id_title", "documents", ["tenant_id", "title"])
    op.create_index("ix_documents_status", "documents", ["status"])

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
        RoleName.CONTENT_ADMIN, sorted(_PRE_MILESTONE_12_PHASE_2_CONTENT_ADMIN_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_12_PHASE_2_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_documents_status", table_name="documents")
    op.drop_index("ix_documents_tenant_id_title", table_name="documents")
    op.drop_table("documents")
