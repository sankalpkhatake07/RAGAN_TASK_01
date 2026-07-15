"""Registration, login, token refresh, and logout use cases.

Each use case owns exactly one `IdentityUnitOfWork` transaction
(CODING_STANDARDS.md §15) and writes its audit trail inside that same
transaction — an audit entry is never a separate, best-effort write.
"""

from datetime import timedelta
from uuid import UUID

from app.application.use_case import UseCase
from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.rate_limiter_port import RateLimiterPort
from app.modules.identity.application.dtos import (
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterUserRequest,
    RegisterUserResponse,
    TokenPairResponse,
)
from app.modules.identity.domain.entities import (
    EmailVerificationToken,
    RefreshToken,
    Session,
    User,
)
from app.modules.identity.domain.enums import AuditAction
from app.modules.identity.domain.exceptions import (
    AccountLockedError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    LoginRateLimitedError,
    RefreshTokenReuseDetectedError,
)
from app.modules.identity.domain.ports.notifications import EmailSenderPort
from app.modules.identity.domain.ports.security import PasswordHasherPort, TokenSignerPort
from app.modules.identity.domain.ports.session_cache import SessionRevocationCachePort
from app.modules.identity.domain.services.password_policy import PasswordPolicy
from app.modules.identity.domain.services.permissions import permissions_for_roles
from app.modules.identity.domain.value_objects import EmailAddress, PlaintextPassword
from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork
from app.shared.utils.datetime_utils import utc_now


class RegisterUserUseCase(UseCase[RegisterUserRequest, RegisterUserResponse]):
    def __init__(
        self,
        uow: IdentityUnitOfWork,
        password_hasher: PasswordHasherPort,
        email_sender: EmailSenderPort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._password_hasher = password_hasher
        self._email_sender = email_sender
        self._settings = settings
        self._policy = PasswordPolicy()

    async def execute(self, request: RegisterUserRequest) -> RegisterUserResponse:
        email = EmailAddress(request.email)
        password = PlaintextPassword(
            request.password, min_length=self._settings.password_min_length
        )
        self._policy.validate_for_registration(password, email)

        async with self._uow:
            if await self._uow.users.email_exists(str(email), tenant_id=request.tenant_id):
                raise EmailAlreadyRegisteredError("An account with this email already exists")

            user = User(
                tenant_id=request.tenant_id,
                email=str(email),
                password_hash=self._password_hasher.hash(password.value),
                display_name=request.display_name,
            )
            await self._uow.users.add(user)

            raw_token = generate_opaque_token()
            verification_token = self._uow.email_verification_tokens
            await verification_token.add(
                _new_verification_token(
                    user_id=user.id,
                    raw_token=raw_token,
                    ttl=timedelta(hours=self._settings.email_verification_token_ttl_hours),
                )
            )

            await self._uow.audit_logs.add(
                _audit_entry(
                    tenant_id=request.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.USER_REGISTERED,
                    target_type="user",
                    target_id=user.id,
                )
            )
            await self._uow.commit()

        await self._email_sender.send_verification_email(user, raw_token)
        return RegisterUserResponse(user_id=user.id, status=user.status.value)


class LoginUseCase(UseCase[LoginRequest, TokenPairResponse]):
    def __init__(
        self,
        uow: IdentityUnitOfWork,
        password_hasher: PasswordHasherPort,
        token_signer: TokenSignerPort,
        rate_limiter: RateLimiterPort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._password_hasher = password_hasher
        self._token_signer = token_signer
        self._rate_limiter = rate_limiter
        self._settings = settings

    async def execute(self, request: LoginRequest) -> TokenPairResponse:
        # Login-specific rate limiting (API_SPEC.md §2), checked before any
        # DB access — two independent keys so a distributed attack across
        # many accounts from one IP is still caught even if no single
        # account's per-email limit trips.
        ip_result = await self._rate_limiter.check(
            f"ratelimit:login:ip:{request.ip_address or 'unknown'}",
            max_requests=self._settings.login_rate_limit_per_ip_per_minute,
            window_seconds=60,
        )
        email_result = await self._rate_limiter.check(
            f"ratelimit:login:email:{request.email.lower()}",
            max_requests=self._settings.login_rate_limit_per_email_per_minute,
            window_seconds=60,
        )
        if not ip_result.allowed or not email_result.allowed:
            retry_after = max(ip_result.reset_after_seconds, email_result.reset_after_seconds)
            raise LoginRateLimitedError("Too many login attempts", retry_after_seconds=retry_after)

        async with self._uow:
            email = EmailAddress(request.email)
            user = await self._uow.users.get_by_email(str(email), tenant_id=request.tenant_id)

            if user is None:
                await self._uow.audit_logs.add(
                    _audit_entry(
                        tenant_id=request.tenant_id,
                        actor_id=None,
                        action=AuditAction.LOGIN_FAILURE,
                        target_type="user",
                        target_id=None,
                        metadata={"reason": "no_such_account"},
                    )
                )
                await self._uow.commit()
                raise InvalidCredentialsError("Invalid email or password")

            if user.is_locked():
                await self._uow.commit()
                retry_after = (
                    int((user.locked_until - utc_now()).total_seconds()) if user.locked_until else 0
                )
                raise AccountLockedError(
                    "Account is temporarily locked", retry_after_seconds=max(retry_after, 0)
                )

            if user.password_hash is None or not self._password_hasher.verify(
                request.password, user.password_hash
            ):
                just_locked = user.register_failed_login(
                    max_attempts=self._settings.account_lockout_max_attempts,
                    lockout_duration=timedelta(
                        minutes=self._settings.account_lockout_duration_minutes
                    ),
                )
                await self._uow.users.save(user)
                await self._uow.audit_logs.add(
                    _audit_entry(
                        tenant_id=request.tenant_id,
                        actor_id=user.id,
                        action=AuditAction.LOGIN_FAILURE,
                        target_type="user",
                        target_id=user.id,
                        metadata={"reason": "bad_password"},
                    )
                )
                if just_locked:
                    await self._uow.audit_logs.add(
                        _audit_entry(
                            tenant_id=request.tenant_id,
                            actor_id=user.id,
                            action=AuditAction.ACCOUNT_LOCKED,
                            target_type="user",
                            target_id=user.id,
                        )
                    )
                await self._uow.commit()
                if just_locked:
                    raise AccountLockedError(
                        "Account is temporarily locked",
                        retry_after_seconds=self._settings.account_lockout_duration_minutes * 60,
                    )
                raise InvalidCredentialsError("Invalid email or password")

            user.register_successful_login()
            await self._uow.users.save(user)

            session = Session(
                user_id=user.id,
                device_label=request.device_label,
                ip_address=request.ip_address,
                user_agent=request.user_agent,
            )
            await self._uow.sessions.add(session)

            token_pair = await _issue_token_pair(
                uow=self._uow,
                token_signer=self._token_signer,
                user=user,
                session_id=session.id,
                settings=self._settings,
            )

            await self._uow.audit_logs.add(
                _audit_entry(
                    tenant_id=request.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.LOGIN_SUCCESS,
                    target_type="session",
                    target_id=session.id,
                )
            )
            await self._uow.commit()

        return token_pair


class RefreshTokenUseCase(UseCase[RefreshTokenRequest, TokenPairResponse]):
    def __init__(
        self,
        uow: IdentityUnitOfWork,
        token_signer: TokenSignerPort,
        session_cache: SessionRevocationCachePort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._token_signer = token_signer
        self._session_cache = session_cache
        self._settings = settings

    async def execute(self, request: RefreshTokenRequest) -> TokenPairResponse:
        presented_hash = hash_opaque_token(request.refresh_token)

        async with self._uow:
            token = await self._uow.refresh_tokens.get_by_token_hash(presented_hash)
            if token is None:
                raise InvalidRefreshTokenError("Refresh token is invalid")

            if token.revoked:
                # Reuse of an already-rotated token: treat as theft, kill
                # the whole session family (SECURITY.md §1).
                await self._uow.refresh_tokens.revoke_all_for_session(token.session_id)
                session = await self._uow.sessions.get_by_id(token.session_id)
                if session is not None and not session.is_revoked:
                    session.revoke()
                    await self._uow.sessions.save(session)
                await self._session_cache.deny(
                    token.session_id,
                    ttl=timedelta(seconds=self._settings.jwt_access_token_ttl_seconds),
                )
                await self._uow.audit_logs.add(
                    _audit_entry(
                        tenant_id=None,
                        actor_id=token.user_id,
                        action=AuditAction.TOKEN_REUSE_DETECTED,
                        target_type="session",
                        target_id=token.session_id,
                    )
                )
                await self._uow.commit()
                raise RefreshTokenReuseDetectedError(
                    "Refresh token reuse detected; session revoked"
                )

            if token.is_expired:
                raise InvalidRefreshTokenError("Refresh token has expired")

            session = await self._uow.sessions.get_by_id(token.session_id)
            if session is None or session.is_revoked:
                raise InvalidRefreshTokenError("Session is no longer active")

            if session.has_exceeded_absolute_lifetime(
                max_lifetime=timedelta(days=self._settings.session_absolute_ttl_days)
            ):
                session.revoke()
                await self._uow.sessions.save(session)
                await self._session_cache.deny(
                    session.id, ttl=timedelta(seconds=self._settings.jwt_access_token_ttl_seconds)
                )
                await self._uow.commit()
                raise InvalidRefreshTokenError("Session exceeded its maximum lifetime")

            user = await self._uow.users.get_by_id(token.user_id)
            if user is None:
                raise InvalidRefreshTokenError("Account no longer exists")

            await self._uow.refresh_tokens.revoke(token.id)
            session.touch_activity()
            await self._uow.sessions.save(session)

            token_pair = await _issue_token_pair(
                uow=self._uow,
                token_signer=self._token_signer,
                user=user,
                session_id=session.id,
                settings=self._settings,
            )

            await self._uow.audit_logs.add(
                _audit_entry(
                    tenant_id=user.tenant_id,
                    actor_id=user.id,
                    action=AuditAction.TOKEN_REFRESHED,
                    target_type="session",
                    target_id=session.id,
                )
            )
            await self._uow.commit()

        return token_pair


class LogoutUseCase(UseCase[LogoutRequest, None]):
    def __init__(
        self,
        uow: IdentityUnitOfWork,
        session_cache: SessionRevocationCachePort,
        settings: Settings,
    ) -> None:
        self._uow = uow
        self._session_cache = session_cache
        self._settings = settings

    async def execute(self, request: LogoutRequest) -> None:
        presented_hash = hash_opaque_token(request.refresh_token)

        async with self._uow:
            token = await self._uow.refresh_tokens.get_by_token_hash(presented_hash)
            if token is None or token.revoked:
                # Logging out with an already-invalid token is a no-op, not
                # an error — the end state the caller wants (logged out) is
                # already true.
                return

            await self._uow.refresh_tokens.revoke_all_for_session(token.session_id)
            session = await self._uow.sessions.get_by_id(token.session_id)
            if session is not None and not session.is_revoked:
                session.revoke()
                await self._uow.sessions.save(session)

            await self._session_cache.deny(
                token.session_id,
                ttl=timedelta(seconds=self._settings.jwt_access_token_ttl_seconds),
            )
            await self._uow.audit_logs.add(
                _audit_entry(
                    tenant_id=None,
                    actor_id=token.user_id,
                    action=AuditAction.LOGOUT,
                    target_type="session",
                    target_id=token.session_id,
                )
            )
            await self._uow.commit()


async def _issue_token_pair(
    *,
    uow: IdentityUnitOfWork,
    token_signer: TokenSignerPort,
    user: User,
    session_id: UUID,
    settings: Settings,
) -> TokenPairResponse:
    """Shared by login and refresh: create a new refresh-token row and a
    matching signed access token."""

    raw_refresh_token = generate_opaque_token()
    refresh_token = RefreshToken(
        user_id=user.id,
        session_id=session_id,
        token_hash=hash_opaque_token(raw_refresh_token),
        expires_at=utc_now() + timedelta(days=settings.refresh_token_ttl_days),
    )
    await uow.refresh_tokens.add(refresh_token)

    permissions = permissions_for_roles(user.role_names)
    access_token = token_signer.issue_access_token(
        user_id=user.id,
        tenant_id=user.tenant_id,
        session_id=session_id,
        permissions=permissions,
        ttl=timedelta(seconds=settings.jwt_access_token_ttl_seconds),
    )

    return TokenPairResponse(
        access_token=access_token,
        refresh_token=raw_refresh_token,
        expires_in_seconds=settings.jwt_access_token_ttl_seconds,
        session_id=session_id,
    )


def _new_verification_token(
    *, user_id: UUID, raw_token: str, ttl: timedelta
) -> EmailVerificationToken:
    return EmailVerificationToken(
        user_id=user_id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=utc_now() + ttl,
    )


def _audit_entry(
    *,
    tenant_id: UUID | None,
    actor_id: UUID | None,
    action: AuditAction,
    target_type: str,
    target_id: UUID | None,
    metadata: dict[str, str] | None = None,
) -> AuditLogEntry:
    return AuditLogEntry(
        tenant_id=tenant_id,
        actor_id=actor_id,
        action=action.value,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata or {},
    )
