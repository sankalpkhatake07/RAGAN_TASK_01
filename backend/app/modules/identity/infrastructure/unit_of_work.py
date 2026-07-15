"""Identity module's Unit of Work: one transactional boundary exposing
every repository a use case might need, all bound to the same session.

Extends Milestone 1's `SqlAlchemyUnitOfWork` rather than reinventing
transaction management — this only adds repository construction on top.
"""

from app.infrastructure.db.audit_log_repository import AuditLogRepository
from app.infrastructure.db.uow import SqlAlchemyUnitOfWork
from app.modules.identity.infrastructure.repositories import (
    EmailVerificationTokenRepository,
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    RoleRepository,
    SessionRepository,
    UserRepository,
)


class IdentityUnitOfWork(SqlAlchemyUnitOfWork):
    """Adds lazily-constructed, session-bound Identity repositories."""

    @property
    def users(self) -> UserRepository:
        return UserRepository(self.session)

    @property
    def roles(self) -> RoleRepository:
        return RoleRepository(self.session)

    @property
    def sessions(self) -> SessionRepository:
        return SessionRepository(self.session)

    @property
    def refresh_tokens(self) -> RefreshTokenRepository:
        return RefreshTokenRepository(self.session)

    @property
    def email_verification_tokens(self) -> EmailVerificationTokenRepository:
        return EmailVerificationTokenRepository(self.session)

    @property
    def password_reset_tokens(self) -> PasswordResetTokenRepository:
        return PasswordResetTokenRepository(self.session)

    @property
    def audit_logs(self) -> AuditLogRepository:
        return AuditLogRepository(self.session)
