"""SQLAlchemy ORM model for the shared `audit_logs` table.

Relocated from `app.modules.identity.infrastructure.models` in Milestone 3
(see `app.domain.audit_log_entry` for the full rationale) — identical
table name, columns, and indexes; only the owning module changed.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.shared.utils.id_utils import generate_entity_id


class AuditLogModel(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_tenant_id_actor_id_created_at", "tenant_id", "actor_id", "created_at"),
        Index("ix_audit_logs_target_type_target_id", "target_type", "target_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=generate_entity_id)
    tenant_id: Mapped[UUID | None] = mapped_column(nullable=True)
    actor_id: Mapped[UUID | None] = mapped_column(nullable=True)
    action: Mapped[str]
    target_type: Mapped[str]
    target_id: Mapped[UUID | None] = mapped_column(nullable=True)
    log_metadata: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
