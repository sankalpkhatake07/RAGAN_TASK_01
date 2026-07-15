"""Enterprise Hybrid Retrieval Engine (Milestone 7).

Revision ID: 0007_retrieval_engine
Revises: 0006_chunk_fulltext_search
Create Date: Milestone 7

Creates the two tables the design explanation assigns to the retrieval
module — `search_queries`, `retrieval_logs` — and updates the
`support_agent`/`platform_admin` rows' `roles.permissions` in place to
add `retrieval:debug:view_any`, mirroring `0005`'s pattern for
`embedding:jobs:view_any`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.services.permissions import ROLE_PERMISSIONS

revision: str = "0007_retrieval_engine"
down_revision: str | None = "0006_chunk_fulltext_search"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRE_MILESTONE_7_SUPPORT_AGENT_PERMISSIONS: list[str] = [
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "ocr:jobs:view_any",
]
_PRE_MILESTONE_7_PLATFORM_ADMIN_PERMISSIONS: list[str] = [
    "ai_platform:registry:manage",
    "chunking:jobs:view_any",
    "embedding:jobs:view_any",
    "feature_flags:manage",
    "iam:roles:manage",
    "ocr:jobs:view_any",
]


def upgrade() -> None:
    op.create_table(
        "search_queries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("query_text", sa.String(), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_search_queries_actor_id_created_at", "search_queries", ["actor_id", "created_at"]
    )

    op.create_table(
        "retrieval_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "search_query_id",
            sa.Uuid(),
            sa.ForeignKey("search_queries.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("embedding_version_id", sa.Uuid(), nullable=True),
        sa.Column("dense_result_count", sa.Integer(), nullable=False),
        sa.Column("sparse_result_count", sa.Integer(), nullable=False),
        sa.Column("fused_result_count", sa.Integer(), nullable=False),
        sa.Column("final_result_count", sa.Integer(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("result_chunk_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_retrieval_logs_search_query_id", "retrieval_logs", ["search_query_id"])
    op.create_index("ix_retrieval_logs_created_at", "retrieval_logs", ["created_at"])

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
        RoleName.SUPPORT_AGENT, sorted(_PRE_MILESTONE_7_SUPPORT_AGENT_PERMISSIONS)
    )
    _update_role_permissions(
        RoleName.PLATFORM_ADMIN, sorted(_PRE_MILESTONE_7_PLATFORM_ADMIN_PERMISSIONS)
    )

    op.drop_index("ix_retrieval_logs_created_at", table_name="retrieval_logs")
    op.drop_index("ix_retrieval_logs_search_query_id", table_name="retrieval_logs")
    op.drop_table("retrieval_logs")
    op.drop_index("ix_search_queries_actor_id_created_at", table_name="search_queries")
    op.drop_table("search_queries")
