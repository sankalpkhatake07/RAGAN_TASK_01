"""Dead Letter Queue (Milestone 13, Production Readiness — Background
Workers).

Revision ID: 0017_dead_letter_queue
Revises: 0016_notifications
Create Date: Milestone 13

Creates `dead_letter_entries` — the platform-wide record of Celery tasks
that exhausted their bounded `RetryEngine` retries, written by
`app.infrastructure.queue.celery_task_runner` and surfaced/replayable via
the `/admin/dlq` API `API_SPEC.md` §11 has referenced since Milestone 1.
No `roles.permissions` change is made by this migration — DLQ admin
endpoints reuse the existing `Permission.AI_PLATFORM_MANAGE` grant
(same operator-only surface as the Analytics Dashboard, Milestone 12
Phase 4) rather than minting a new permission for one small admin
surface.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_dead_letter_queue"
down_revision: str | None = "0016_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dead_letter_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("task_name", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.String(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("replayed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replayed_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_dead_letter_entries_status_created_at",
        "dead_letter_entries",
        ["status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_dead_letter_entries_status_created_at", table_name="dead_letter_entries")
    op.drop_table("dead_letter_entries")
