"""SQLAlchemy ORM models for the Feature Flags module's two tables
(`ARCHITECTURE.md` §14, `docs/DATABASE.md`).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Index, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class FeatureFlagModel(Base):
    __tablename__ = "feature_flags"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    key: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str]
    default_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    assignments: Mapped[list["FeatureFlagAssignmentModel"]] = relationship(
        back_populates="flag",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class FeatureFlagAssignmentModel(Base):
    __tablename__ = "feature_flag_assignments"
    __table_args__ = (
        UniqueConstraint("flag_id", "targeting_key", name="uq_flag_assignments_flag_id_key"),
        Index("ix_flag_assignments_flag_id", "flag_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    flag_id: Mapped[UUID] = mapped_column(ForeignKey("feature_flags.id", ondelete="CASCADE"))
    targeting_key: Mapped[str]
    enabled: Mapped[bool] = mapped_column(Boolean)

    flag: Mapped[FeatureFlagModel] = relationship(back_populates="assignments")
