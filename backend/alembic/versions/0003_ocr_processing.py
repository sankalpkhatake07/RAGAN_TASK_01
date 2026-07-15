"""OCR Processing Engine (Milestone 4).

Revision ID: 0003_ocr_processing
Revises: 0002_ai_platform_feature_flags
Create Date: Milestone 4

Creates the four tables `OCR_DESIGN.md` and `docs/DATABASE.md` assign to
the OCR module — `ocr_jobs`, `ocr_pages`, `ocr_regions`, `ocr_results` —
superseding the single-table, `regions jsonb`-blob placeholder sketch the
original ER diagram carried (never implemented) with a normalized schema.
Also updates the `support_agent` **and** `platform_admin` rows'
`roles.permissions` in place to add `ocr:jobs:view_any` (`API_SPEC.md` §3's
"owner or support role" read access) — `platform_admin` inherits every
`support_agent` permission (`permissions.py`'s `_INHERITS_FROM`), so its
seeded row needs the same addition, for the same reason `0002` had to
update it directly: `0001`'s seed is a point-in-time snapshot that does
not update itself when `ROLE_PERMISSIONS` changes, and (per this
codebase's established convention, `permissions_for_roles()`) runtime
authorization actually reads the in-memory `ROLE_PERMISSIONS` computed
from Python source, not this column — this `UPDATE` keeps the seeded row
accurate for anyone querying `roles` directly, not because the app's own
authorization checks depend on it.

Note: numbered `0003` (not `0004`) — no `0003` migration currently
exists; a "Knowledge Base Content Ingestion" milestone was designed but
never implemented, so this is the actual next migration in sequence.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0003_ocr_processing"
down_revision: str | None = "0002_ai_platform_feature_flags"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The exact permission sets as seeded by 0001/0002 (before this
# migration's addition) — hardcoded here, not derived from current
# source, so `downgrade()` is self-contained.
_PRE_MILESTONE_4_SUPPORT_AGENT_PERMISSIONS: list[str] = []
_PRE_MILESTONE_4_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "feature_flags:manage",
    "iam:roles:manage",
]


def upgrade() -> None:
    op.create_table(
        "ocr_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="queued"),
        sa.Column("source_file_type", sa.String(), nullable=False),
        sa.Column("source_storage_key", sa.String(), nullable=False),
        sa.Column("source_mime_type", sa.String(), nullable=False),
        sa.Column("source_file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("source_sha256_hash", sa.String(), nullable=False),
        sa.Column("hint_subject", sa.String(), nullable=True),
        sa.Column("overall_confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("language_detected", sa.String(), nullable=True),
        sa.Column("engine_used", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column("pages_total", sa.Integer(), nullable=True),
        sa.Column("pages_completed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_ocr_jobs_user_id_status", "ocr_jobs", ["user_id", "status"])
    op.create_index(
        "ix_ocr_jobs_tenant_id_source_sha256_hash",
        "ocr_jobs",
        ["tenant_id", "source_sha256_hash"],
    )

    op.create_table(
        "ocr_pages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "ocr_job_id",
            sa.Uuid(),
            sa.ForeignKey("ocr_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("width_px", sa.Integer(), nullable=False),
        sa.Column("height_px", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("ocr_job_id", "page_number", name="uq_ocr_pages_job_id_page_number"),
    )

    op.create_table(
        "ocr_regions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "ocr_page_id",
            sa.Uuid(),
            sa.ForeignKey("ocr_pages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("region_type", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=True),
        sa.Column("bounding_box", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("reading_order", sa.Integer(), nullable=False),
        sa.Column("engine_used", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_ocr_regions_ocr_page_id", "ocr_regions", ["ocr_page_id"])

    op.create_table(
        "ocr_results",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "ocr_job_id",
            sa.Uuid(),
            sa.ForeignKey("ocr_jobs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("full_text", sa.String(), nullable=False),
        sa.Column("overall_confidence", sa.Numeric(5, 4), nullable=False),
        sa.Column("language", sa.String(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("region_count", sa.Integer(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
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
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_4_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_4_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_table("ocr_results")
    op.drop_index("ix_ocr_regions_ocr_page_id", table_name="ocr_regions")
    op.drop_table("ocr_regions")
    op.drop_table("ocr_pages")
    op.drop_index("ix_ocr_jobs_tenant_id_source_sha256_hash", table_name="ocr_jobs")
    op.drop_index("ix_ocr_jobs_user_id_status", table_name="ocr_jobs")
    op.drop_table("ocr_jobs")
