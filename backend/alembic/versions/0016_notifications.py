"""Notifications: Email + Webhook (Milestone 12, Phase 5).

Revision ID: 0016_notifications
Revises: 0015_curriculum_management
Create Date: Milestone 12

Creates `notification_logs` — a real, persisted delivery record (audit
trail of what was sent, to whom, on which channel, and whether it
succeeded), not a fire-and-forget side effect with no evidence. No
`roles.permissions` change — `GET /notifications` is self-service
(a user reads their own notification history), gated by authentication
alone, the same pattern Profile/Settings established.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_notifications"
down_revision: str | None = "0015_curriculum_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notification_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("target", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error_message", sa.String(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_notification_logs_user_id_created_at", "notification_logs", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_notification_logs_user_id_created_at", table_name="notification_logs")
    op.drop_table("notification_logs")
