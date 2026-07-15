"""User Management + Role Management (Milestone 12, Admin Features) —
the read side. Role assignment itself (`AssignRoleUseCase`) has existed
since Milestone 2; this closes the "list users" / "list roles"
visibility gap `API_SPEC.md` §11 always referenced (`GET /admin/users`)
but no use case ever implemented.
"""

from app.application.use_case import UseCase
from app.modules.identity.application.dtos import ListUsersRequest, RoleSummary, UserSummary
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork


class ListUsersUseCase(UseCase[ListUsersRequest, list[UserSummary]]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListUsersRequest) -> list[UserSummary]:
        async with self._uow:
            users = await self._uow.users.list_users(
                tenant_id=request.tenant_id, limit=request.limit, offset=request.offset
            )
            return [
                UserSummary(
                    id=user.id,
                    email=user.email,
                    display_name=user.display_name,
                    status=user.status.value,
                    roles=user.role_names,
                )
                for user in users
            ]


class ListRolesUseCase(UseCase[None, list[RoleSummary]]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: None = None) -> list[RoleSummary]:
        async with self._uow:
            roles = await self._uow.roles.list_by_names(frozenset(r.value for r in RoleName))
            return [
                RoleSummary(id=role.id, name=role.name, permissions=role.permissions)
                for role in roles
            ]
