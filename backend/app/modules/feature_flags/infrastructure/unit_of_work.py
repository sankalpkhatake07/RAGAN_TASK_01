"""Feature Flags module's Unit of Work: one transactional boundary
exposing every repository a use case might need, all bound to the same
session.

Extends Milestone 1's `SqlAlchemyUnitOfWork` rather than reinventing
transaction management (matching `app.modules.identity.infrastructure.
unit_of_work.IdentityUnitOfWork`'s established pattern) — and, like
Identity, exposes `.audit_logs` backed by the foundation-level, shared
`AuditLogRepository`.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.feature_flags.infrastructure.repositories import FeatureFlagRepository


class FeatureFlagsUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound Feature Flags repositories."""

    @property
    def flags(self) -> FeatureFlagRepository:
        return FeatureFlagRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
