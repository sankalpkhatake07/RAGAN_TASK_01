"""SQLAlchemy ORM models for the Identity module's nine tables (DATABASE.md §2).

Column-level choices (naming, nullability, indexes) mirror `DATABASE.md`
§2/§3 exactly; the two additive gaps (`users.failed_login_attempts`/
`locked_until`, and the verification/reset token tables) are called out in
this milestone's design explanation and in the updated `DATABASE.md`.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, Table, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id

user_roles_table = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", Uuid, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("assigned_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


class TenantModel(Base):
    __tablename__ = "tenants"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    plan_tier: Mapped[str] = mapped_column(default="direct")
    status: Mapped[str] = mapped_column(default="active")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RoleModel(Base):
    __tablename__ = "roles"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    name: Mapped[str] = mapped_column(unique=True)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list)

    # `lazy="selectin"` (not the SQLAlchemy default, plain "select") is
    # required for async sessions: without it, any code path that touches
    # `.users`/`.roles` on a model that wasn't already eager-loaded via an
    # explicit `selectinload(...)` query option (e.g. a freshly `add()`-ed
    # row) triggers an implicit lazy load, which raises
    # `sqlalchemy.exc.MissingGreenlet` under AsyncSession — this makes
    # eager loading the safe default everywhere, with the explicit
    # `selectinload()` calls in `repositories.py`'s read queries kept for
    # clarity/performance predictability on top, not as the only guard.
    users: Mapped[list["UserModel"]] = relationship(
        secondary=user_roles_table, back_populates="roles", lazy="selectin"
    )


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_tenant_id_status", "tenant_id", "status"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True
    )
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None] = mapped_column(nullable=True)
    display_name: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending_verification")
    email_verified_at: Mapped[datetime | None] = mapped_column(nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(nullable=True)
    preferences: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    # See `RoleModel.users`'s comment: `lazy="selectin"` is required for
    # async-safe access, not just a performance tweak.
    roles: Mapped[list[RoleModel]] = relationship(
        secondary=user_roles_table, back_populates="users", lazy="selectin"
    )


class SessionModel(Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("ix_sessions_user_id_revoked_at", "user_id", "revoked_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_label: Mapped[str | None] = mapped_column(nullable=True)
    ip_address: Mapped[str | None] = mapped_column(nullable=True)
    user_agent: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)


class RefreshTokenModel(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_user_id_revoked", "user_id", "revoked"),
        Index("ix_refresh_tokens_session_id", "session_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    session_id: Mapped[UUID] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    revoked: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EmailVerificationTokenModel(Base):
    __tablename__ = "email_verification_tokens"
    __table_args__ = (Index("ix_email_verification_tokens_user_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PasswordResetTokenModel(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (Index("ix_password_reset_tokens_user_id", "user_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
