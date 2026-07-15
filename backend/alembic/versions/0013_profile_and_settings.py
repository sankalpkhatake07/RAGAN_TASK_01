"""Profile & Settings (Milestone 12, Phase 2).

Revision ID: 0013_profile_and_settings
Revises: 0012_question_orchestration
Create Date: Milestone 12

Adds `users.preferences` (JSON) — a free-form, student-owned preferences
bag (grade level, subject focus, notification opt-in, preferred response
format) backing the new `PUT /auth/me` (Profile) and `GET`/`PUT
/auth/me/settings` (Settings) endpoints. No `roles.permissions` change —
Profile/Settings are self-service, gated by authentication alone (a user
can only ever read/write their own record), not a new permission.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_profile_and_settings"
down_revision: str | None = "0012_question_orchestration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("preferences", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("users", "preferences")
