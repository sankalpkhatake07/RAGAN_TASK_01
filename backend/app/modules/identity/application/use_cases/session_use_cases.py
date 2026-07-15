"""Device-session listing and revocation ("log out other devices")."""

from datetime import timedelta

from app.application.use_case import UseCase
from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.identity.application.dtos import (
    ListSessionsRequest,
    RevokeSessionRequest,
    SessionSummary,
)
from app.modules.identity.domain.enums import AuditAction
from app.modules.identity.domain.exceptions import SessionNotFoundError
from app.modules.identity.domain.ports.session_cache import SessionRevocationCachePort
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork


class ListSessionsUseCase(UseCase[ListSessionsRequest, list[SessionSummary]]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListSessionsRequest) -> list[SessionSummary]:
        async with self._uow:
            sessions = await self._uow.sessions.list_active_for_user(request.user_id)
            return [
                SessionSummary(
                    id=session.id,
                    device_label=session.device_label,
                    ip_address=session.ip_address,
                    created_at=session.created_at,
                    last_seen_at=session.last_seen_at,
                    is_current=session.id == request.current_session_id,
                )
                for session in sessions
            ]


class RevokeSessionUseCase(UseCase[RevokeSessionRequest, None]):
    def __init__(
        self,
        uow: IdentityUnitOfWork,
        session_cache: SessionRevocationCachePort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._session_cache = session_cache
        self._settings = settings

    async def execute(self, request: RevokeSessionRequest) -> None:
        async with self._uow:
            session = await self._uow.sessions.get_by_id(request.session_id)
            # A session that doesn't exist and one that belongs to another
            # user get the identical NotFound response — never disclose
            # that a session ID is valid but owned by someone else.
            if session is None or session.user_id != request.user_id:
                raise SessionNotFoundError("Session not found")

            if not session.is_revoked:
                session.revoke()
                await self._uow.sessions.save(session)
                await self._uow.refresh_tokens.revoke_all_for_session(session.id)
                await self._session_cache.deny(
                    session.id,
                    ttl=timedelta(seconds=self._settings.jwt_access_token_ttl_seconds),
                )

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    actor_id=request.user_id,
                    action=AuditAction.SESSION_REVOKED.value,
                    target_type="session",
                    target_id=session.id,
                )
            )
            await self._uow.commit()
