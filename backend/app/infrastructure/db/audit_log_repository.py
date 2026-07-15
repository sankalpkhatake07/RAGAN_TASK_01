"""SQLAlchemy repository implementing `AuditLogRepositoryPort`.

Relocated from `app.modules.identity.infrastructure.repositories` in
Milestone 3 (see `app.domain.audit_log_entry` for the full rationale) —
identical mapping/query logic; only the owning module changed.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.audit_log_repository_port import AuditLogRepositoryPort
from app.infrastructure.db.audit_log_model import AuditLogModel
from app.infrastructure.db.repository import BaseSQLAlchemyRepository


class AuditLogRepository(
    BaseSQLAlchemyRepository[AuditLogEntry, AuditLogModel], AuditLogRepositoryPort
):
    model_type = AuditLogModel

    def _to_entity(self, model: AuditLogModel) -> AuditLogEntry:
        return AuditLogEntry(
            id=model.id,
            tenant_id=model.tenant_id,
            actor_id=model.actor_id,
            action=model.action,
            target_type=model.target_type,
            target_id=model.target_id,
            metadata=dict(model.log_metadata),
            created_at=model.created_at,
            updated_at=model.created_at,
        )

    def _to_model(self, entity: AuditLogEntry) -> AuditLogModel:
        return AuditLogModel(
            id=entity.id,
            tenant_id=entity.tenant_id,
            actor_id=entity.actor_id,
            action=entity.action,
            target_type=entity.target_type,
            target_id=entity.target_id,
            log_metadata=dict(entity.metadata),
        )

    async def list_for_actor(
        self, actor_id: UUID, *, since: datetime | None = None
    ) -> list[AuditLogEntry]:
        stmt = select(AuditLogModel).where(AuditLogModel.actor_id == actor_id)
        if since is not None:
            stmt = stmt.where(AuditLogModel.created_at >= since)
        stmt = stmt.order_by(AuditLogModel.created_at.desc())
        result = await self._session.execute(stmt)
        return [self._to_entity(model) for model in result.scalars().all()]
