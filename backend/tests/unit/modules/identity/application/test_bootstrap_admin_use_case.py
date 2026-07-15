"""Unit tests for `BootstrapAdminUseCase` (RC-1 Phase 5)."""

import pytest

from app.modules.identity.application.dtos import BootstrapAdminRequest
from app.modules.identity.application.use_cases.bootstrap_admin_use_case import (
    BootstrapAdminUseCase,
)
from app.modules.identity.domain.entities import Role, User
from app.modules.identity.domain.enums import RoleName
from app.modules.identity.domain.exceptions import RoleNotFoundError
from tests.unit.modules.identity.application.fakes import (
    FakeIdentityUnitOfWork,
    FakePasswordHasher,
)


def _seed_platform_admin_role(uow: FakeIdentityUnitOfWork) -> Role:
    role = Role(name=RoleName.PLATFORM_ADMIN.value, permissions=frozenset({"iam:roles:manage"}))
    uow.roles.by_id[role.id] = role
    return role


async def test_bootstrap_creates_active_admin_and_audits_it() -> None:
    uow = FakeIdentityUnitOfWork()
    _seed_platform_admin_role(uow)

    use_case = BootstrapAdminUseCase(uow, FakePasswordHasher(), password_min_length=12)
    result = await use_case.execute(
        BootstrapAdminRequest(
            email="ops-admin@example.com",
            password="Str0ng-Bootstrap-Passw0rd!",
            display_name="Ops Admin",
        )
    )

    assert result.user_created is True
    assert result.role_granted is True
    assert uow.committed is True
    created = uow.users.by_id[result.user_id]
    assert created.status.value == "active"
    assert created.email_verified_at is not None
    assert result.user_id in uow.users.assigned_roles
    assert len(uow.audit_logs.entries) == 1
    assert uow.audit_logs.entries[0].metadata["mode"] == "created"


async def test_bootstrap_never_persists_the_plaintext_password() -> None:
    uow = FakeIdentityUnitOfWork()
    _seed_platform_admin_role(uow)

    use_case = BootstrapAdminUseCase(uow, FakePasswordHasher(), password_min_length=12)
    result = await use_case.execute(
        BootstrapAdminRequest(
            email="ops-admin@example.com",
            password="Str0ng-Bootstrap-Passw0rd!",
            display_name="Ops Admin",
        )
    )

    created = uow.users.by_id[result.user_id]
    assert created.password_hash != "Str0ng-Bootstrap-Passw0rd!"
    assert created.password_hash == "hashed::Str0ng-Bootstrap-Passw0rd!"


async def test_bootstrap_rejects_default_unsafe_passwords() -> None:
    uow = FakeIdentityUnitOfWork()
    _seed_platform_admin_role(uow)

    use_case = BootstrapAdminUseCase(uow, FakePasswordHasher(), password_min_length=8)
    with pytest.raises(ValueError, match="unsafe"):
        await use_case.execute(
            BootstrapAdminRequest(
                email="ops-admin@example.com", password="admin123", display_name="Ops Admin"
            )
        )
    assert uow.committed is False
    assert uow.users.by_id == {}


async def test_bootstrap_raises_when_platform_admin_role_missing() -> None:
    uow = FakeIdentityUnitOfWork()  # role never seeded — migrations not run

    use_case = BootstrapAdminUseCase(uow, FakePasswordHasher(), password_min_length=12)
    with pytest.raises(RoleNotFoundError):
        await use_case.execute(
            BootstrapAdminRequest(
                email="ops-admin@example.com",
                password="Str0ng-Bootstrap-Passw0rd!",
                display_name="Ops Admin",
            )
        )


async def test_bootstrap_never_creates_a_second_user_for_the_same_email() -> None:
    """Full idempotency (never re-granting an already-held role, never
    writing a second audit entry) requires `role_names` to reflect a
    just-persisted grant — real behavior via the SQL repository's
    `selectinload`, verified separately against real Postgres in
    `tests/integration/modules/identity/test_bootstrap_admin.py`. This
    fake-backed test covers the invariant it *can* faithfully simulate:
    re-running against an existing email never creates a duplicate user
    row."""

    uow = FakeIdentityUnitOfWork()
    _seed_platform_admin_role(uow)
    use_case = BootstrapAdminUseCase(uow, FakePasswordHasher(), password_min_length=12)
    request = BootstrapAdminRequest(
        email="ops-admin@example.com",
        password="Str0ng-Bootstrap-Passw0rd!",
        display_name="Ops Admin",
    )

    first = await use_case.execute(request)
    assert first.user_created is True

    second = await use_case.execute(request)
    assert second.user_id == first.user_id
    assert second.user_created is False
    assert len(uow.users.by_id) == 1


async def test_bootstrap_grants_role_to_existing_non_admin_account() -> None:
    uow = FakeIdentityUnitOfWork()
    role = _seed_platform_admin_role(uow)
    existing = User(email="already-registered@example.com", display_name="Existing User")
    uow.users.by_id[existing.id] = existing

    use_case = BootstrapAdminUseCase(uow, FakePasswordHasher(), password_min_length=12)
    result = await use_case.execute(
        BootstrapAdminRequest(
            email="already-registered@example.com",
            password="Str0ng-Bootstrap-Passw0rd!",
            display_name="Ops Admin",
        )
    )

    assert result.user_created is False
    assert result.role_granted is True
    assert result.user_id == existing.id
    assert role.id in uow.users.assigned_roles[existing.id]
    assert uow.audit_logs.entries[0].metadata["mode"] == "role_granted"
