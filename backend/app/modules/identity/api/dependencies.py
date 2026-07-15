"""FastAPI `Depends` providers for the Identity module.

Every use case is constructed here, per request, from the composition
root's adapters (`app.core.container.Container`, extended in Milestone 2)
— routers depend on these functions, never on a concrete adapter or the
container itself (ARCHITECTURE.md §6).
"""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request

from app.api.dependencies import get_container
from app.core.config import Settings
from app.core.container import Container
from app.domain.exceptions import AuthenticationError
from app.modules.identity.application.dtos import CurrentUserResponse
from app.modules.identity.application.use_cases.admin_directory_use_cases import (
    ListRolesUseCase,
    ListUsersUseCase,
)
from app.modules.identity.application.use_cases.auth_use_cases import (
    LoginUseCase,
    LogoutUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
)
from app.modules.identity.application.use_cases.password_reset_use_cases import (
    RequestPasswordResetUseCase,
    ResetPasswordUseCase,
)
from app.modules.identity.application.use_cases.query_use_cases import (
    GetCurrentUserUseCase,
    GetSettingsUseCase,
    UpdateProfileUseCase,
    UpdateSettingsUseCase,
)
from app.modules.identity.application.use_cases.role_use_cases import AssignRoleUseCase
from app.modules.identity.application.use_cases.session_use_cases import (
    ListSessionsUseCase,
    RevokeSessionUseCase,
)
from app.modules.identity.application.use_cases.verification_use_cases import (
    RequestEmailVerificationUseCase,
    VerifyEmailUseCase,
)
from app.modules.identity.domain.exceptions import InsufficientPermissionError
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_identity_uow(container: ContainerDep) -> IdentityUnitOfWork:
    return IdentityUnitOfWork(container.db_session_factory)


IdentityUowDep = Annotated[IdentityUnitOfWork, Depends(get_identity_uow)]


def get_register_use_case(uow: IdentityUowDep, container: ContainerDep) -> RegisterUserUseCase:
    return RegisterUserUseCase(
        uow, container.password_hasher, container.email_sender, container.settings
    )


def get_login_use_case(uow: IdentityUowDep, container: ContainerDep) -> LoginUseCase:
    return LoginUseCase(
        uow,
        container.password_hasher,
        container.token_signer,
        container.rate_limiter,
        container.settings,
    )


def get_refresh_use_case(uow: IdentityUowDep, container: ContainerDep) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(
        uow, container.token_signer, container.session_revocation_cache, container.settings
    )


def get_logout_use_case(uow: IdentityUowDep, container: ContainerDep) -> LogoutUseCase:
    return LogoutUseCase(uow, container.session_revocation_cache, container.settings)


def get_current_user_use_case(uow: IdentityUowDep) -> GetCurrentUserUseCase:
    return GetCurrentUserUseCase(uow)


def get_update_profile_use_case(uow: IdentityUowDep) -> UpdateProfileUseCase:
    return UpdateProfileUseCase(uow)


def get_settings_use_case(uow: IdentityUowDep) -> GetSettingsUseCase:
    return GetSettingsUseCase(uow)


def get_update_settings_use_case(uow: IdentityUowDep) -> UpdateSettingsUseCase:
    return UpdateSettingsUseCase(uow)


def get_list_sessions_use_case(uow: IdentityUowDep) -> ListSessionsUseCase:
    return ListSessionsUseCase(uow)


def get_revoke_session_use_case(
    uow: IdentityUowDep, container: ContainerDep
) -> RevokeSessionUseCase:
    return RevokeSessionUseCase(uow, container.session_revocation_cache, container.settings)


def get_request_email_verification_use_case(
    uow: IdentityUowDep, container: ContainerDep
) -> RequestEmailVerificationUseCase:
    return RequestEmailVerificationUseCase(uow, container.email_sender, container.settings)


def get_verify_email_use_case(uow: IdentityUowDep) -> VerifyEmailUseCase:
    return VerifyEmailUseCase(uow)


def get_request_password_reset_use_case(
    uow: IdentityUowDep, container: ContainerDep
) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(uow, container.email_sender, container.settings)


def get_reset_password_use_case(
    uow: IdentityUowDep, container: ContainerDep
) -> ResetPasswordUseCase:
    return ResetPasswordUseCase(
        uow, container.password_hasher, container.session_revocation_cache, container.settings
    )


def get_assign_role_use_case(uow: IdentityUowDep) -> AssignRoleUseCase:
    return AssignRoleUseCase(uow)


def get_list_users_use_case(uow: IdentityUowDep) -> ListUsersUseCase:
    return ListUsersUseCase(uow)


def get_list_roles_use_case(uow: IdentityUowDep) -> ListRolesUseCase:
    return ListRolesUseCase(uow)


# --- Authentication / authorization dependencies -----------------------


def get_current_principal(request: Request) -> AccessTokenClaims:
    """Return the verified principal `AuthenticationMiddleware` attached to
    this request. Raises `AuthenticationError` (-> 401 via the shared
    exception handler) if the request carried no valid token — this is the
    per-route authorization gate; `AuthenticationMiddleware` itself never
    rejects a request, it only resolves who (if anyone) is asking.
    """

    principal: AccessTokenClaims | None = getattr(request.state, "principal", None)
    if principal is None:
        raise AuthenticationError("Authentication required")
    return principal


CurrentPrincipalDep = Annotated[AccessTokenClaims, Depends(get_current_principal)]


def require_permission(permission: str) -> Callable[[AccessTokenClaims], AccessTokenClaims]:
    """Return a `Depends`-compatible callable enforcing `permission` is in
    the caller's resolved permission set (SECURITY.md §2 RBAC)."""

    def _check(principal: CurrentPrincipalDep) -> AccessTokenClaims:
        if permission not in principal.permissions:
            raise InsufficientPermissionError(f"Missing required permission: {permission}")
        return principal

    return _check


async def get_current_user_response(
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetCurrentUserUseCase, Depends(get_current_user_use_case)],
) -> CurrentUserResponse:
    return await use_case.execute(principal.user_id)


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_user_agent(user_agent: Annotated[str | None, Header()] = None) -> str | None:
    return user_agent


def get_settings_for_identity(container: ContainerDep) -> Settings:
    return container.settings


def get_current_tenant_id(principal: CurrentPrincipalDep) -> UUID | None:
    return principal.tenant_id
