"""Identity & Access API routes (API_SPEC.md §2, extended in Milestone 2
with the session-management endpoints that weren't previously enumerated).

Every handler: parse request via DTO, call exactly one use case, map the
result to a response DTO (CODING_STANDARDS.md §13) — no business logic,
no direct repository/adapter access here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import (
    CurrentPrincipalDep,
    get_assign_role_use_case,
    get_client_ip,
    get_current_user_response,
    get_list_roles_use_case,
    get_list_sessions_use_case,
    get_list_users_use_case,
    get_login_use_case,
    get_logout_use_case,
    get_refresh_use_case,
    get_register_use_case,
    get_request_email_verification_use_case,
    get_request_password_reset_use_case,
    get_reset_password_use_case,
    get_revoke_session_use_case,
    get_settings_use_case,
    get_update_profile_use_case,
    get_update_settings_use_case,
    get_user_agent,
    get_verify_email_use_case,
    require_permission,
)
from app.modules.identity.api.schemas import (
    AssignRoleRequestSchema,
    CurrentUserSchema,
    GenericAcceptedSchema,
    LoginRequestSchema,
    LogoutRequestSchema,
    PasswordResetCompleteSchema,
    PasswordResetRequestSchema,
    RefreshRequestSchema,
    RegisterRequestSchema,
    RegisterResponseSchema,
    RoleSummarySchema,
    SessionSchema,
    SettingsSchema,
    TokenPairResponseSchema,
    UpdateProfileRequestSchema,
    UpdateSettingsRequestSchema,
    UserSummarySchema,
    VerifyEmailRequestSchema,
)
from app.modules.identity.application.dtos import (
    AssignRoleRequest,
    CurrentUserResponse,
    ListSessionsRequest,
    ListUsersRequest,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterUserRequest,
    RequestEmailVerificationRequest,
    RequestPasswordResetRequest,
    ResetPasswordRequest,
    RevokeSessionRequest,
    TokenPairResponse,
    UpdateProfileRequest,
    UpdateSettingsRequest,
    VerifyEmailRequest,
)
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
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/auth", tags=["identity"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


@router.post(
    "/register",
    response_model=ResponseEnvelope[RegisterResponseSchema],
    status_code=status.HTTP_201_CREATED,
)
async def register(
    body: RegisterRequestSchema,
    use_case: Annotated[RegisterUserUseCase, Depends(get_register_use_case)],
) -> ResponseEnvelope[RegisterResponseSchema]:
    result = await use_case.execute(
        RegisterUserRequest(
            email=body.email,
            password=body.password,
            display_name=body.display_name,
        )
    )
    return ResponseEnvelope(
        data=RegisterResponseSchema(user_id=result.user_id, status=result.status), meta=_meta()
    )


@router.post("/login", response_model=ResponseEnvelope[TokenPairResponseSchema])
async def login(
    body: LoginRequestSchema,
    use_case: Annotated[LoginUseCase, Depends(get_login_use_case)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
    user_agent: Annotated[str | None, Depends(get_user_agent)],
) -> ResponseEnvelope[TokenPairResponseSchema]:
    result: TokenPairResponse = await use_case.execute(
        LoginRequest(
            email=body.email,
            password=body.password,
            tenant_id=None,
            ip_address=ip_address,
            user_agent=user_agent,
            device_label=body.device_label,
        )
    )
    return ResponseEnvelope(data=_to_token_schema(result), meta=_meta())


@router.post("/refresh", response_model=ResponseEnvelope[TokenPairResponseSchema])
async def refresh(
    body: RefreshRequestSchema,
    use_case: Annotated[RefreshTokenUseCase, Depends(get_refresh_use_case)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
    user_agent: Annotated[str | None, Depends(get_user_agent)],
) -> ResponseEnvelope[TokenPairResponseSchema]:
    result = await use_case.execute(
        RefreshTokenRequest(
            refresh_token=body.refresh_token, ip_address=ip_address, user_agent=user_agent
        )
    )
    return ResponseEnvelope(data=_to_token_schema(result), meta=_meta())


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: LogoutRequestSchema,
    use_case: Annotated[LogoutUseCase, Depends(get_logout_use_case)],
) -> None:
    await use_case.execute(LogoutRequest(refresh_token=body.refresh_token))


def _to_current_user_schema(current_user: CurrentUserResponse) -> CurrentUserSchema:
    return CurrentUserSchema(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
        status=current_user.status,
        tenant_id=current_user.tenant_id,
        roles=sorted(current_user.roles),
        permissions=sorted(current_user.permissions),
        preferences=current_user.preferences,
    )


@router.get("/me", response_model=ResponseEnvelope[CurrentUserSchema])
async def get_me(
    current_user: Annotated[CurrentUserResponse, Depends(get_current_user_response)],
) -> ResponseEnvelope[CurrentUserSchema]:
    return ResponseEnvelope(data=_to_current_user_schema(current_user), meta=_meta())


@router.put("/me", response_model=ResponseEnvelope[CurrentUserSchema])
async def update_profile(
    body: UpdateProfileRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[UpdateProfileUseCase, Depends(get_update_profile_use_case)],
) -> ResponseEnvelope[CurrentUserSchema]:
    result = await use_case.execute(
        UpdateProfileRequest(actor_id=principal.user_id, display_name=body.display_name)
    )
    return ResponseEnvelope(data=_to_current_user_schema(result), meta=_meta())


@router.get("/me/settings", response_model=ResponseEnvelope[SettingsSchema])
async def get_settings(
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetSettingsUseCase, Depends(get_settings_use_case)],
) -> ResponseEnvelope[SettingsSchema]:
    result = await use_case.execute(principal.user_id)
    return ResponseEnvelope(data=SettingsSchema(preferences=result.preferences), meta=_meta())


@router.put("/me/settings", response_model=ResponseEnvelope[SettingsSchema])
async def update_settings(
    body: UpdateSettingsRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[UpdateSettingsUseCase, Depends(get_update_settings_use_case)],
) -> ResponseEnvelope[SettingsSchema]:
    result = await use_case.execute(
        UpdateSettingsRequest(actor_id=principal.user_id, preferences=body.preferences)
    )
    return ResponseEnvelope(data=SettingsSchema(preferences=result.preferences), meta=_meta())


@router.get("/sessions", response_model=ResponseEnvelope[list[SessionSchema]])
async def list_sessions(
    principal: CurrentPrincipalDep,
    use_case: Annotated[ListSessionsUseCase, Depends(get_list_sessions_use_case)],
) -> ResponseEnvelope[list[SessionSchema]]:
    sessions = await use_case.execute(
        ListSessionsRequest(user_id=principal.user_id, current_session_id=principal.session_id)
    )
    return ResponseEnvelope(
        data=[
            SessionSchema(
                id=s.id,
                device_label=s.device_label,
                ip_address=s.ip_address,
                created_at=s.created_at,
                last_seen_at=s.last_seen_at,
                is_current=s.is_current,
            )
            for s in sessions
        ],
        meta=_meta(),
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[RevokeSessionUseCase, Depends(get_revoke_session_use_case)],
) -> None:
    await use_case.execute(RevokeSessionRequest(user_id=principal.user_id, session_id=session_id))


@router.post("/email/verify/resend", status_code=status.HTTP_202_ACCEPTED)
async def resend_email_verification(
    principal: CurrentPrincipalDep,
    use_case: Annotated[
        RequestEmailVerificationUseCase, Depends(get_request_email_verification_use_case)
    ],
) -> None:
    await use_case.execute(RequestEmailVerificationRequest(user_id=principal.user_id))


@router.post("/email/verify", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(
    body: VerifyEmailRequestSchema,
    use_case: Annotated[VerifyEmailUseCase, Depends(get_verify_email_use_case)],
) -> None:
    await use_case.execute(VerifyEmailRequest(token=body.token))


@router.post("/password/reset-request", response_model=ResponseEnvelope[GenericAcceptedSchema])
async def request_password_reset(
    body: PasswordResetRequestSchema,
    use_case: Annotated[RequestPasswordResetUseCase, Depends(get_request_password_reset_use_case)],
) -> ResponseEnvelope[GenericAcceptedSchema]:
    # Always the same response regardless of whether the email matched an
    # account — see the use case's docstring on why.
    await use_case.execute(RequestPasswordResetRequest(email=body.email, tenant_id=None))
    return ResponseEnvelope(data=GenericAcceptedSchema(), meta=_meta())


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    body: PasswordResetCompleteSchema,
    use_case: Annotated[ResetPasswordUseCase, Depends(get_reset_password_use_case)],
) -> None:
    await use_case.execute(ResetPasswordRequest(token=body.token, new_password=body.new_password))


admin_router = APIRouter(prefix="/admin/users", tags=["identity-admin"])


@admin_router.put("/{user_id}/roles", status_code=status.HTTP_204_NO_CONTENT)
async def assign_role(
    user_id: UUID,
    body: AssignRoleRequestSchema,
    principal: Annotated[
        AccessTokenClaims, Depends(require_permission(Permission.IAM_ROLES_MANAGE))
    ],
    use_case: Annotated[AssignRoleUseCase, Depends(get_assign_role_use_case)],
) -> None:
    await use_case.execute(
        AssignRoleRequest(
            actor_id=principal.user_id,
            target_user_id=user_id,
            role_name=body.role_name,
        )
    )


@admin_router.get("", response_model=ResponseEnvelope[list[UserSummarySchema]])
async def list_users(
    principal: Annotated[
        AccessTokenClaims, Depends(require_permission(Permission.IAM_ROLES_MANAGE))
    ],
    use_case: Annotated[ListUsersUseCase, Depends(get_list_users_use_case)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ResponseEnvelope[list[UserSummarySchema]]:
    results = await use_case.execute(
        ListUsersRequest(tenant_id=principal.tenant_id, limit=limit, offset=offset)
    )
    return ResponseEnvelope(
        data=[
            UserSummarySchema(
                id=r.id,
                email=r.email,
                display_name=r.display_name,
                status=r.status,
                roles=sorted(r.roles),
            )
            for r in results
        ],
        meta=_meta(),
    )


roles_router = APIRouter(prefix="/admin/roles", tags=["identity-admin"])


@roles_router.get("", response_model=ResponseEnvelope[list[RoleSummarySchema]])
async def list_roles(
    principal: Annotated[
        AccessTokenClaims, Depends(require_permission(Permission.IAM_ROLES_MANAGE))
    ],
    use_case: Annotated[ListRolesUseCase, Depends(get_list_roles_use_case)],
) -> ResponseEnvelope[list[RoleSummarySchema]]:
    results = await use_case.execute(None)
    return ResponseEnvelope(
        data=[
            RoleSummarySchema(id=r.id, name=r.name, permissions=sorted(r.permissions))
            for r in results
        ],
        meta=_meta(),
    )


def _to_token_schema(result: TokenPairResponse) -> TokenPairResponseSchema:
    return TokenPairResponseSchema(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        expires_in=result.expires_in_seconds,
    )
