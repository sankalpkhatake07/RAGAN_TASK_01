"""OCR module's Unit of Work: one transactional boundary exposing every
repository a use case might need, all bound to the same session.

Extends Milestone 1's `SqlAlchemyUnitOfWork` rather than reinventing
transaction management, and exposes `.audit_logs` backed by the
foundation-level, shared `AuditLogRepository` — the same established
pattern every module since Milestone 3 follows.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.ocr.infrastructure.repositories import (
    OCRJobRepository,
    OCRPageRepository,
    OCRRegionRepository,
    OCRResultRepository,
)


class OCRUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound OCR repositories."""

    @property
    def jobs(self) -> OCRJobRepository:
        return OCRJobRepository(self.session)

    @property
    def pages(self) -> OCRPageRepository:
        return OCRPageRepository(self.session)

    @property
    def regions(self) -> OCRRegionRepository:
        return OCRRegionRepository(self.session)

    @property
    def results(self) -> OCRResultRepository:
        return OCRResultRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
