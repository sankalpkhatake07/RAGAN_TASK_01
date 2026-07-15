"""Role assignment.

Permission enforcement (`iam:roles:manage`) happens at the API layer via
`require_permission` (CODING_STANDARDS.md §13: authorization is a
dependency/middleware concern, never re-implemented per use case) — this
use case trusts that it is only ever invoked by an already-authorized
caller and focuses purely on the domain operation.
"""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.identity.application.dtos import AssignRoleRequest
from app.modules.identity.domain.enums import AuditAction
from app.modules.identity.domain.exceptions import RoleNotFoundError, UserNotFoundError
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork


class AssignRoleUseCase(UseCase[AssignRoleRequest, None]):
    def __init__(self, uow: IdentityUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: AssignRoleRequest) -> None:
        async with self._uow:
            role = await self._uow.roles.get_by_name(request.role_name)
            if role is None:
                raise RoleNotFoundError(f"Role '{request.role_name}' does not exist")

            target_user = await self._uow.users.get_by_id(request.target_user_id)
            if target_user is None:
                raise UserNotFoundError("Target user not found")

            await self._uow.users.assign_role(target_user.id, role.id)

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=target_user.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.ROLE_ASSIGNED.value,
                    target_type="user",
                    target_id=target_user.id,
                    metadata={"role": request.role_name},
                )
            )
            await self._uow.commit()
