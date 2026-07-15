"""Unit tests for `AssignRoleUseCase`."""

import pytest

from app.modules.identity.application.dtos import AssignRoleRequest
from app.modules.identity.application.use_cases.role_use_cases import AssignRoleUseCase
from app.modules.identity.domain.entities import Role, User
from app.modules.identity.domain.exceptions import RoleNotFoundError, UserNotFoundError
from tests.unit.modules.identity.application.fakes import FakeIdentityUnitOfWork


async def test_assign_role_grants_the_role_and_audits_it() -> None:
    uow = FakeIdentityUnitOfWork()
    role = Role(name="platform_admin", permissions=frozenset({"iam:roles:manage"}))
    uow.roles.by_id[role.id] = role
    target = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[target.id] = target
    actor = User(email="admin@example.com", display_name="Admin")

    use_case = AssignRoleUseCase(uow)
    await use_case.execute(
        AssignRoleRequest(actor_id=actor.id, target_user_id=target.id, role_name="platform_admin")
    )

    assert uow.committed is True
    assert len(uow.audit_logs.entries) == 1
    assert uow.audit_logs.entries[0].metadata == {"role": "platform_admin"}


async def test_assign_role_raises_for_unknown_role() -> None:
    uow = FakeIdentityUnitOfWork()
    target = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[target.id] = target

    use_case = AssignRoleUseCase(uow)
    with pytest.raises(RoleNotFoundError):
        await use_case.execute(
            AssignRoleRequest(
                actor_id=target.id, target_user_id=target.id, role_name="not-a-real-role"
            )
        )


async def test_assign_role_raises_for_unknown_target_user() -> None:
    uow = FakeIdentityUnitOfWork()
    role = Role(name="student", permissions=frozenset())
    uow.roles.by_id[role.id] = role

    use_case = AssignRoleUseCase(uow)
    with pytest.raises(UserNotFoundError):
        from uuid import uuid4

        await use_case.execute(
            AssignRoleRequest(actor_id=uuid4(), target_user_id=uuid4(), role_name="student")
        )
