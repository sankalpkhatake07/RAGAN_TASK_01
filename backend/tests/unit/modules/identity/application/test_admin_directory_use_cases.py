from uuid import uuid4

from app.modules.identity.application.dtos import ListUsersRequest
from app.modules.identity.application.use_cases.admin_directory_use_cases import (
    ListRolesUseCase,
    ListUsersUseCase,
)
from app.modules.identity.domain.entities import Role, User
from app.modules.identity.domain.enums import UserStatus
from tests.unit.modules.identity.application.fakes import FakeIdentityUnitOfWork


async def test_list_users_returns_only_users_in_tenant_scope() -> None:
    uow = FakeIdentityUnitOfWork()
    tenant_id = uuid4()
    in_tenant = User(
        tenant_id=tenant_id,
        email="a@example.com",
        display_name="A",
        status=UserStatus.ACTIVE,
    )
    other_tenant = User(
        tenant_id=uuid4(), email="b@example.com", display_name="B", status=UserStatus.ACTIVE
    )
    await uow.users.add(in_tenant)
    await uow.users.add(other_tenant)

    results = await ListUsersUseCase(uow).execute(ListUsersRequest(tenant_id=tenant_id))
    assert len(results) == 1
    assert results[0].email == "a@example.com"


async def test_list_roles_returns_every_seeded_role() -> None:
    uow = FakeIdentityUnitOfWork()
    uow.roles = type(uow.roles)(
        roles=[
            Role(name="student", permissions=frozenset()),
            Role(name="platform_admin", permissions=frozenset({"iam:roles:manage"})),
        ]
    )

    results = await ListRolesUseCase(uow).execute(None)
    names = {r.name for r in results}
    assert "student" in names
    assert "platform_admin" in names
