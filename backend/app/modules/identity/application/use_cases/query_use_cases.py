"""Read-only queries against the authenticated principal, plus Profile
Update and Settings (Milestone 12 — Student Features)."""

from uuid import UUID

from app.application.use_case import UseCase
from app.modules.identity.application.dtos import (
    CurrentUserResponse,
    SettingsResponse,
    UpdateProfileRequest,
    UpdateSettingsRequest,
)
from app.modules.identity.domain.entities import User
from app.modules.identity.domain.exceptions import UserNotFoundError
from app.modules.identity.domain.services.permissions import permissions_for_roles
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork


def _to_current_user_response(user: User, permissions: frozenset[str]) -> CurrentUserResponse:
    return CurrentUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        status=user.status.value,
        tenant_id=user.tenant_id,
        roles=user.role_names,
        permissions=permissions,
        preferences=user.preferences,
    )


class GetCurrentUserUseCase(UseCase[UUID, CurrentUserResponse]):
    """Request type is just the authenticated user's ID (resolved by
    `AuthenticationMiddleware` from the verified access token)."""

    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UUID) -> CurrentUserResponse:
        async with self._uow:
            user = await self._uow.users.get_by_id(request)
            if user is None:
                raise UserNotFoundError("User not found")
            return _to_current_user_response(user, permissions_for_roles(user.role_names))


class UpdateProfileUseCase(UseCase[UpdateProfileRequest, CurrentUserResponse]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UpdateProfileRequest) -> CurrentUserResponse:
        async with self._uow:
            user = await self._uow.users.get_by_id(request.actor_id)
            if user is None:
                raise UserNotFoundError("User not found")
            user.update_profile(display_name=request.display_name)
            await self._uow.users.save(user)
            await self._uow.commit()
            return _to_current_user_response(user, permissions_for_roles(user.role_names))


class GetSettingsUseCase(UseCase[UUID, SettingsResponse]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UUID) -> SettingsResponse:
        async with self._uow:
            user = await self._uow.users.get_by_id(request)
            if user is None:
                raise UserNotFoundError("User not found")
            return SettingsResponse(preferences=user.preferences)


class UpdateSettingsUseCase(UseCase[UpdateSettingsRequest, SettingsResponse]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: UpdateSettingsRequest) -> SettingsResponse:
        async with self._uow:
            user = await self._uow.users.get_by_id(request.actor_id)
            if user is None:
                raise UserNotFoundError("User not found")
            user.update_preferences(request.preferences)
            await self._uow.users.save(user)
            await self._uow.commit()
            return SettingsResponse(preferences=user.preferences)
