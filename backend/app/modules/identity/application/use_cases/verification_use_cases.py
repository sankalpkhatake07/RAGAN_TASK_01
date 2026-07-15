"""Email verification: (re)issuing and consuming verification tokens."""

from datetime import timedelta

from app.application.use_case import UseCase
from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.identity.application.dtos import (
    RequestEmailVerificationRequest,
    VerifyEmailRequest,
)
from app.modules.identity.domain.entities import EmailVerificationToken
from app.modules.identity.domain.enums import AuditAction
from app.modules.identity.domain.exceptions import InvalidTokenError, UserNotFoundError
from app.modules.identity.domain.ports.notifications import EmailSenderPort
from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork
from app.shared.utils.datetime_utils import utc_now


class RequestEmailVerificationUseCase(UseCase[RequestEmailVerificationRequest, None]):
    def __init__(
        self, uow: IdentityUnitOfWork, email_sender: EmailSenderPort, settings: Settings
    ) -> None:
        self._uow = uow
        self._email_sender = email_sender
        self._settings = settings

    async def execute(self, request: RequestEmailVerificationRequest) -> None:
        async with self._uow:
            user = await self._uow.users.get_by_id(request.user_id)
            if user is None:
                raise UserNotFoundError("User not found")

            if user.is_email_verified:
                return

            raw_token = generate_opaque_token()
            token = EmailVerificationToken(
                user_id=user.id,
                token_hash=hash_opaque_token(raw_token),
                expires_at=utc_now()
                + timedelta(hours=self._settings.email_verification_token_ttl_hours),
            )
            await self._uow.email_verification_tokens.add(token)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=user.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.EMAIL_VERIFICATION_REQUESTED.value,
                    target_type="user",
                    target_id=user.id,
                )
            )
            await self._uow.commit()

        await self._email_sender.send_verification_email(user, raw_token)


class VerifyEmailUseCase(UseCase[VerifyEmailRequest, None]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: VerifyEmailRequest) -> None:
        token_hash = hash_opaque_token(request.token)

        async with self._uow:
            token = await self._uow.email_verification_tokens.get_by_token_hash(token_hash)
            if token is None or not token.is_valid:
                raise InvalidTokenError("Verification token is invalid or expired")

            user = await self._uow.users.get_by_id(token.user_id)
            if user is None:
                raise UserNotFoundError("User not found")

            user.mark_email_verified()
            await self._uow.users.save(user)
            await self._uow.email_verification_tokens.mark_used(token.id, utc_now())

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=user.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.EMAIL_VERIFIED.value,
                    target_type="user",
                    target_id=user.id,
                )
            )
            await self._uow.commit()
