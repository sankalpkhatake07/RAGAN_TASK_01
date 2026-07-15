"""Password reset request/completion.

`RequestPasswordResetUseCase` never reveals whether an account exists for
the given email — the API always returns the same generic response either
way (enforced at the API layer; this use case simply does nothing when no
account matches, rather than raising a distinguishable error).
"""

from datetime import timedelta

from app.application.use_case import UseCase
from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.identity.application.dtos import (
    RequestPasswordResetRequest,
    ResetPasswordRequest,
)
from app.modules.identity.domain.entities import PasswordResetToken
from app.modules.identity.domain.enums import AuditAction
from app.modules.identity.domain.exceptions import InvalidTokenError, UserNotFoundError
from app.modules.identity.domain.ports.notifications import EmailSenderPort
from app.modules.identity.domain.ports.security import PasswordHasherPort
from app.modules.identity.domain.ports.session_cache import SessionRevocationCachePort
from app.modules.identity.domain.services.password_policy import PasswordPolicy
from app.modules.identity.domain.value_objects import EmailAddress, PlaintextPassword
from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork
from app.shared.utils.datetime_utils import utc_now


class RequestPasswordResetUseCase(UseCase[RequestPasswordResetRequest, None]):
    def __init__(
        self, uow: IdentityUnitOfWork, email_sender: EmailSenderPort, settings: Settings
    ) -> None:
        self._uow = uow
        self._email_sender = email_sender
        self._settings = settings

    async def execute(self, request: RequestPasswordResetRequest) -> None:
        async with self._uow:
            user = await self._uow.users.get_by_email(
                str(EmailAddress(request.email)), tenant_id=request.tenant_id
            )
            if user is None:
                await self._uow.commit()
                return

            raw_token = generate_opaque_token()
            token = PasswordResetToken(
                user_id=user.id,
                token_hash=hash_opaque_token(raw_token),
                expires_at=utc_now()
                + timedelta(hours=self._settings.password_reset_token_ttl_hours),
            )
            await self._uow.password_reset_tokens.add(token)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=user.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.PASSWORD_RESET_REQUESTED.value,
                    target_type="user",
                    target_id=user.id,
                )
            )
            await self._uow.commit()

        await self._email_sender.send_password_reset_email(user, raw_token)


class ResetPasswordUseCase(UseCase[ResetPasswordRequest, None]):
    """Completing a reset also revokes every existing session — a password
    reset is frequently a response to suspected compromise, so leaving old
    sessions alive would defeat the point (SECURITY.md §1)."""

    def __init__(
        self,
        uow: IdentityUnitOfWork,
        password_hasher: PasswordHasherPort,
        session_cache: SessionRevocationCachePort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._password_hasher = password_hasher
        self._session_cache = session_cache
        self._settings = settings
        self._policy = PasswordPolicy()

    async def execute(self, request: ResetPasswordRequest) -> None:
        token_hash = hash_opaque_token(request.token)

        async with self._uow:
            token = await self._uow.password_reset_tokens.get_by_token_hash(token_hash)
            if token is None or not token.is_valid:
                raise InvalidTokenError("Password reset token is invalid or expired")

            user = await self._uow.users.get_by_id(token.user_id)
            if user is None:
                raise UserNotFoundError("User not found")

            new_password = PlaintextPassword(
                request.new_password, min_length=self._settings.password_min_length
            )
            self._policy.validate_for_reset(new_password, user)

            user.set_password_hash(self._password_hasher.hash(new_password.value))
            await self._uow.users.save(user)
            await self._uow.password_reset_tokens.mark_used(token.id, utc_now())

            revoked_session_ids = await self._uow.sessions.revoke_all_for_user(user.id)
            for session_id in revoked_session_ids:
                await self._uow.refresh_tokens.revoke_all_for_session(session_id)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=user.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.PASSWORD_RESET_COMPLETED.value,
                    target_type="user",
                    target_id=user.id,
                )
            )
            await self._uow.commit()

        for session_id in revoked_session_ids:
            await self._session_cache.deny(
                session_id, ttl=timedelta(seconds=self._settings.jwt_access_token_ttl_seconds)
            )
