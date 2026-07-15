"""Chunking module's Unit of Work: one transactional boundary exposing
every repository a use case might need, all bound to the same session.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.chunking.infrastructure.repositories import (
    ChunkMetadataRepository,
    ChunkRelationRepository,
    ChunkRepository,
    ProcessingJobRepository,
)


class ChunkingUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound chunking repositories."""

    @property
    def jobs(self) -> ProcessingJobRepository:
        return ProcessingJobRepository(self.session)

    @property
    def chunks(self) -> ChunkRepository:
        return ChunkRepository(self.session)

    @property
    def chunk_metadata(self) -> ChunkMetadataRepository:
        return ChunkMetadataRepository(self.session)

    @property
    def chunk_relations(self) -> ChunkRelationRepository:
        return ChunkRelationRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
