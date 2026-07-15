from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class NotificationLogModel(Base):
    __tablename__ = "notification_logs"
    __table_args__ = (Index("ix_notification_logs_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    user_id: Mapped[UUID]
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    channel: Mapped[str]
    event_type: Mapped[str]
    target: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str]
    error_message: Mapped[str | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
