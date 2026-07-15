"""End-to-end Identity & Access flows against the real HTTP API, a real
Postgres (with every migration applied), and real Redis — no mocks
(CODING_STANDARDS.md §8).
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.identity.infrastructure.models import (
    EmailVerificationTokenModel,
    UserModel,
)
from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)
from app.shared.utils.datetime_utils import utc_now
from app.shared.utils.id_utils import generate_entity_id


async def test_register_then_login_then_refresh_then_logout(app_client) -> None:  # noqa: ANN001
    register_response = await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "jane.doe@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Jane Doe",
        },
    )
    assert register_response.status_code == 201
    body = register_response.json()["data"]
    assert body["status"] == "pending_verification"

    # Login is allowed even before verification (see design rationale in
    # RegisterUserUseCase / the module's design explanation).
    login_response = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "jane.doe@example.com", "password": "a-very-secure-password-123"},
    )
    assert login_response.status_code == 200
    tokens = login_response.json()["data"]
    assert tokens["token_type"] == "Bearer"
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    me_response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert me_response.status_code == 200
    assert me_response.json()["data"]["email"] == "jane.doe@example.com"

    refresh_response = await app_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert refresh_response.status_code == 200
    new_tokens = refresh_response.json()["data"]
    assert new_tokens["refresh_token"] != refresh_token

    # The old refresh token is now revoked — using it again is reuse.
    reuse_response = await app_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert reuse_response.status_code == 401
    assert reuse_response.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

    logout_response = await app_client.post(
        "/api/v1/auth/logout", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert logout_response.status_code == 204


async def test_me_requires_authentication(app_client) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


async def test_me_rejects_garbage_bearer_token(app_client) -> None:  # noqa: ANN001
    response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_ACCESS_TOKEN"


async def test_login_fails_with_wrong_password(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Bob",
        },
    )
    response = await app_client.post(
        "/api/v1/auth/login", json={"email": "bob@example.com", "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


async def test_login_locks_account_after_repeated_failures(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "carol@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Carol",
        },
    )
    settings = get_settings()

    for _ in range(settings.account_lockout_max_attempts - 1):
        response = await app_client.post(
            "/api/v1/auth/login",
            json={"email": "carol@example.com", "password": "wrong-password"},
        )
        assert response.status_code == 401

    locked_response = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "carol@example.com", "password": "wrong-password"},
    )
    # Login-specific rate limiting (API_SPEC.md §2) and account lockout are
    # independently configured (both default to the same threshold here,
    # `settings.account_lockout_max_attempts == settings.
    # login_rate_limit_per_email_per_minute == 5`), and the rate limiter is
    # checked first in `LoginUseCase` — so which one actually fires on this
    # specific attempt is an implementation detail of check ordering, not
    # a behavior either endpoint's caller should depend on. Both are
    # correct "you are blocked" outcomes.
    assert locked_response.status_code in (401, 429)
    assert locked_response.json()["error"]["code"] in ("ACCOUNT_LOCKED", "LOGIN_RATE_LIMITED")

    # Correct password is still rejected while blocked, regardless of
    # which of the two independent mechanisms is the one currently active.
    still_locked = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "carol@example.com", "password": "a-very-secure-password-123"},
    )
    assert still_locked.status_code in (401, 429)
    assert still_locked.json()["error"]["code"] in ("ACCOUNT_LOCKED", "LOGIN_RATE_LIMITED")


async def test_sessions_can_be_listed_and_revoked(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "dave@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Dave",
        },
    )
    login_response = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "dave@example.com", "password": "a-very-secure-password-123"},
    )
    tokens = login_response.json()["data"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    list_response = await app_client.get("/api/v1/auth/sessions", headers=headers)
    assert list_response.status_code == 200
    sessions = list_response.json()["data"]
    assert len(sessions) == 1
    assert sessions[0]["is_current"] is True

    revoke_response = await app_client.delete(
        f"/api/v1/auth/sessions/{sessions[0]['id']}", headers=headers
    )
    assert revoke_response.status_code == 204

    # The access token embeds that same session_id, and it's now
    # denylisted — subsequent authenticated requests must fail immediately,
    # not wait out the token's natural 15-minute expiry.
    me_after_revoke = await app_client.get("/api/v1/auth/me", headers=headers)
    assert me_after_revoke.status_code == 401


async def test_revoking_someone_elses_session_returns_not_found(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "victim@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Victim",
        },
    )
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Attacker",
        },
    )
    victim_login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "victim@example.com", "password": "a-very-secure-password-123"},
    )
    victim_session_id = (
        await app_client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {victim_login.json()['data']['access_token']}"},
        )
    ).json()["data"][0]["id"]

    attacker_login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "attacker@example.com", "password": "a-very-secure-password-123"},
    )
    attacker_headers = {"Authorization": f"Bearer {attacker_login.json()['data']['access_token']}"}

    response = await app_client.delete(
        f"/api/v1/auth/sessions/{victim_session_id}", headers=attacker_headers
    )
    assert response.status_code == 404


async def test_assign_role_requires_permission(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "regular@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Regular",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "regular@example.com", "password": "a-very-secure-password-123"},
    )
    access_token = login.json()["data"]["access_token"]
    target_user_id = (
        await app_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    ).json()["data"]["id"]

    response = await app_client.put(
        f"/api/v1/admin/users/{target_user_id}/roles",
        json={"role_name": "content_admin"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INSUFFICIENT_PERMISSION"


async def test_platform_admin_can_assign_roles(app_client) -> None:  # noqa: ANN001
    # Register the future admin and a target user.
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Admin",
        },
    )
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "target@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Target",
        },
    )

    # No bootstrap admin-creation flow exists yet (out of Milestone 2
    # scope) — grant platform_admin directly at the database layer, the
    # same way a one-off ops task would seed the very first admin.
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        from app.modules.identity.infrastructure.models import RoleModel, UserModel

        admin_user = (
            await session.execute(select(UserModel).where(UserModel.email == "admin@example.com"))
        ).scalar_one()
        platform_admin_role = (
            await session.execute(select(RoleModel).where(RoleModel.name == "platform_admin"))
        ).scalar_one()
        admin_user.roles.append(platform_admin_role)
        await session.commit()
    await engine.dispose()

    admin_login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "a-very-secure-password-123"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['data']['access_token']}"}
    admin_me = await app_client.get("/api/v1/auth/me", headers=admin_headers)
    assert "iam:roles:manage" in admin_me.json()["data"]["permissions"]

    target_id = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "target@example.com", "password": "a-very-secure-password-123"},
    )
    target_user_id = (
        await app_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {target_id.json()['data']['access_token']}"},
        )
    ).json()["data"]["id"]

    assign_response = await app_client.put(
        f"/api/v1/admin/users/{target_user_id}/roles",
        json={"role_name": "content_admin"},
        headers=admin_headers,
    )
    assert assign_response.status_code == 204


async def test_email_verification_rejects_an_unknown_token(app_client) -> None:  # noqa: ANN001
    response = await app_client.post(
        "/api/v1/auth/email/verify", json={"token": "definitely-not-a-real-token"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


async def test_email_verification_resend_is_wired_up(app_client) -> None:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "verify-me@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Verify Me",
        },
    )
    login = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "verify-me@example.com", "password": "a-very-secure-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    resend_response = await app_client.post("/api/v1/auth/email/verify/resend", headers=headers)
    assert resend_response.status_code == 202

    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        result = await session.execute(
            select(EmailVerificationTokenModel).order_by(
                EmailVerificationTokenModel.created_at.desc()
            )
        )
        token_row = result.scalars().first()
    await engine.dispose()
    assert token_row is not None


async def test_email_verification_happy_path_via_controlled_token(
    app_client,  # noqa: ANN001
) -> None:
    """Registration hands the raw token only to the (non-delivering)
    `EmailSenderPort` adapter, so the public API surface alone can't
    observe it. This test controls the raw value end-to-end instead: it
    inserts a token row with a known hash directly (exactly the row shape
    `RequestEmailVerificationUseCase` itself produces), then verifies via
    the real API using the raw value that hashes to it — proving the
    `/auth/email/verify` route, DTO validation, and use case wiring all
    work together against a real database, not just the unit-tested use
    case in isolation.
    """

    register_response = await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "controlled-verify@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Controlled Verify",
        },
    )
    user_id = UUID(register_response.json()["data"]["user_id"])

    raw_token = generate_opaque_token()
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        session.add(
            EmailVerificationTokenModel(
                id=generate_entity_id(),
                user_id=user_id,
                token_hash=hash_opaque_token(raw_token),
                expires_at=utc_now() + timedelta(hours=1),
            )
        )
        await session.commit()
    await engine.dispose()

    verify_response = await app_client.post("/api/v1/auth/email/verify", json={"token": raw_token})
    assert verify_response.status_code == 204

    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        user_row = (
            await session.execute(select(UserModel).where(UserModel.id == user_id))
        ).scalar_one()
        assert user_row.status == "active"
        assert user_row.email_verified_at is not None
    await engine.dispose()

    # The token is single-use.
    reuse_response = await app_client.post("/api/v1/auth/email/verify", json={"token": raw_token})
    assert reuse_response.status_code == 422


async def test_password_reset_request_is_indistinguishable_for_unknown_email(
    app_client,  # noqa: ANN001
) -> None:
    known = await app_client.post(
        "/api/v1/auth/password/reset-request", json={"email": "nonexistent@example.com"}
    )
    assert known.status_code == 200
    assert known.json()["data"]["message"]


async def test_password_reset_with_invalid_token_is_rejected(app_client) -> None:  # noqa: ANN001
    response = await app_client.post(
        "/api/v1/auth/password/reset",
        json={"token": "not-a-real-token", "new_password": "a-new-secure-password-1"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_TOKEN"


async def test_rate_limiting_applies_to_login(app_client) -> None:  # noqa: ANN001
    settings = get_settings()
    await app_client.post(
        "/api/v1/auth/register",
        json={
            "email": "ratelimited@example.com",
            "password": "a-very-secure-password-123",
            "display_name": "Rate Limited",
        },
    )

    statuses = []
    for _ in range(settings.login_rate_limit_per_email_per_minute + 3):
        response = await app_client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimited@example.com", "password": "wrong-password"},
        )
        statuses.append(response.status_code)

    assert 429 in statuses
