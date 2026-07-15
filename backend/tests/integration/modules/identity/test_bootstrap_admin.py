"""Real-Postgres/real-Redis regression coverage for RC-1 Phase 5's
`BootstrapAdminUseCase` — the exact use case `scripts/bootstrap_admin.py`
drives. Exercises the same repository queries (`get_by_email` with its
`selectinload(UserModel.roles)`) the CLI runs in production, so
idempotency here reflects real persisted role state, not an in-memory
fake's simplification (see `tests/unit/modules/identity/application/
test_bootstrap_admin_use_case.py`'s docstring note).
"""

import pytest

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.identity.application.dtos import BootstrapAdminRequest
from app.modules.identity.application.use_cases.bootstrap_admin_use_case import (
    BootstrapAdminUseCase,
)
from app.modules.identity.infrastructure.password_hasher import Argon2idPasswordHasher
from app.modules.identity.infrastructure.unit_of_work import IdentityUnitOfWork


async def test_bootstrap_admin_creates_account_that_can_log_in_via_real_api(
    app_client,  # noqa: ANN001
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    uow = IdentityUnitOfWork(session_factory)
    use_case = BootstrapAdminUseCase(
        uow, Argon2idPasswordHasher(), password_min_length=settings.password_min_length
    )

    result = await use_case.execute(
        BootstrapAdminRequest(
            email="bootstrap-admin@example.com",
            password="Str0ng-Bootstrap-Passw0rd-2026!",
            display_name="Bootstrap Admin",
        )
    )
    await engine.dispose()

    assert result.user_created is True
    assert result.role_granted is True

    login = await app_client.post(
        "/api/v1/auth/login",
        json={
            "email": "bootstrap-admin@example.com",
            "password": "Str0ng-Bootstrap-Passw0rd-2026!",
        },
    )
    assert login.status_code == 200
    token = login.json()["data"]["access_token"]

    me = await app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_data = me.json()["data"]
    assert me_data["roles"] == ["platform_admin"]
    assert me_data["status"] == "active"
    assert "iam:roles:manage" in me_data["permissions"]


async def test_bootstrap_admin_is_idempotent_against_real_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    request = BootstrapAdminRequest(
        email="bootstrap-admin-idempotent@example.com",
        password="Str0ng-Bootstrap-Passw0rd-2026!",
        display_name="Bootstrap Admin",
    )

    first = await BootstrapAdminUseCase(
        IdentityUnitOfWork(session_factory),
        Argon2idPasswordHasher(),
        password_min_length=settings.password_min_length,
    ).execute(request)
    assert first.user_created is True
    assert first.role_granted is True

    # A second run against the real database re-fetches the user via
    # `get_by_email`'s `selectinload(UserModel.roles)` — the just-
    # committed role grant is genuinely visible, so this must be a
    # pure no-op: no duplicate user, no duplicate role grant, no
    # duplicate audit entry.
    second = await BootstrapAdminUseCase(
        IdentityUnitOfWork(session_factory),
        Argon2idPasswordHasher(),
        password_min_length=settings.password_min_length,
    ).execute(request)
    await engine.dispose()

    assert second.user_id == first.user_id
    assert second.user_created is False
    assert second.role_granted is False


async def test_bootstrap_admin_rejects_unsafe_default_password_against_real_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    use_case = BootstrapAdminUseCase(
        IdentityUnitOfWork(session_factory),
        Argon2idPasswordHasher(),
        password_min_length=settings.password_min_length,
    )

    try:
        with pytest.raises(ValueError, match="unsafe"):
            await use_case.execute(
                BootstrapAdminRequest(
                    email="bootstrap-admin-unsafe@example.com",
                    password="changeme",
                    display_name="Bootstrap Admin",
                )
            )
    finally:
        await engine.dispose()
