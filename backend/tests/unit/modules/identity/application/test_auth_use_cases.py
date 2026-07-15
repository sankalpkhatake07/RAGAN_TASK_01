"""Unit tests for registration/login/refresh/logout use cases, against
in-memory fakes — the highest-risk logic (lockout progression, token
rotation, reuse detection) verified fast and without a database.
"""

import pytest

from app.core.config import Settings
from app.modules.identity.application.dtos import (
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterUserRequest,
)
from app.modules.identity.application.use_cases.auth_use_cases import (
    LoginUseCase,
    LogoutUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
)
from app.modules.identity.domain.exceptions import (
    AccountLockedError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    RefreshTokenReuseDetectedError,
)
from tests.unit.modules.identity.application.fakes import (
    FakeEmailSender,
    FakeIdentityUnitOfWork,
    FakePasswordHasher,
    FakeRateLimiter,
    FakeSessionRevocationCache,
    FakeTokenSigner,
)


def always_allow_rate_limiter() -> FakeRateLimiter:
    return FakeRateLimiter(allow=True)


@pytest.fixture
def uow() -> FakeIdentityUnitOfWork:
    return FakeIdentityUnitOfWork()


async def test_register_creates_pending_verification_user(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    use_case = RegisterUserUseCase(uow, FakePasswordHasher(), FakeEmailSender(), settings)

    result = await use_case.execute(
        RegisterUserRequest(
            email="jane@example.com", password="a-long-secure-password", display_name="Jane"
        )
    )

    assert result.status == "pending_verification"
    assert uow.committed is True
    assert len(uow.audit_logs.entries) == 1


async def test_register_rejects_duplicate_email(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    use_case = RegisterUserUseCase(uow, FakePasswordHasher(), FakeEmailSender(), settings)
    request = RegisterUserRequest(
        email="jane@example.com", password="a-long-secure-password", display_name="Jane"
    )
    await use_case.execute(request)

    with pytest.raises(EmailAlreadyRegisteredError):
        await use_case.execute(request)


async def test_register_sends_verification_email_with_raw_token(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    email_sender = FakeEmailSender()
    use_case = RegisterUserUseCase(uow, FakePasswordHasher(), email_sender, settings)

    await use_case.execute(
        RegisterUserRequest(
            email="jane@example.com", password="a-long-secure-password", display_name="Jane"
        )
    )

    assert len(email_sender.verification_emails) == 1
    _, raw_token = email_sender.verification_emails[0]
    assert raw_token  # non-empty


async def _register_and_return(
    uow: FakeIdentityUnitOfWork, settings: Settings, *, email: str = "jane@example.com"
):  # noqa: ANN201
    password_hasher = FakePasswordHasher()
    register = RegisterUserUseCase(uow, password_hasher, FakeEmailSender(), settings)
    result = await register.execute(
        RegisterUserRequest(email=email, password="a-long-secure-password", display_name="Jane")
    )
    return uow.users.by_id[result.user_id]


async def test_login_succeeds_with_correct_credentials(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    await _register_and_return(uow, settings)
    login = LoginUseCase(
        uow, FakePasswordHasher(), FakeTokenSigner(), always_allow_rate_limiter(), settings
    )

    result = await login.execute(
        LoginRequest(
            email="jane@example.com",
            password="a-long-secure-password",
            tenant_id=None,
            ip_address="127.0.0.1",
            user_agent="pytest",
            device_label=None,
        )
    )

    assert result.access_token.startswith("fake-access-token-")
    assert result.refresh_token


async def test_login_fails_for_unknown_email(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    login = LoginUseCase(
        uow, FakePasswordHasher(), FakeTokenSigner(), always_allow_rate_limiter(), settings
    )
    with pytest.raises(InvalidCredentialsError):
        await login.execute(
            LoginRequest(
                email="nobody@example.com",
                password="whatever12345",
                tenant_id=None,
                ip_address="127.0.0.1",
                user_agent="pytest",
                device_label=None,
            )
        )


async def test_login_locks_account_after_max_failed_attempts(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    await _register_and_return(uow, settings)
    login = LoginUseCase(
        uow, FakePasswordHasher(), FakeTokenSigner(), always_allow_rate_limiter(), settings
    )
    bad_request = LoginRequest(
        email="jane@example.com",
        password="wrong-password",
        tenant_id=None,
        ip_address="127.0.0.1",
        user_agent="pytest",
        device_label=None,
    )

    for _ in range(settings.account_lockout_max_attempts - 1):
        with pytest.raises(InvalidCredentialsError):
            await login.execute(bad_request)

    with pytest.raises(AccountLockedError):
        await login.execute(bad_request)

    # Even the *correct* password is now rejected until the lockout clears.
    good_request = LoginRequest(
        email="jane@example.com",
        password="a-long-secure-password",
        tenant_id=None,
        ip_address="127.0.0.1",
        user_agent="pytest",
        device_label=None,
    )
    with pytest.raises(AccountLockedError):
        await login.execute(good_request)


async def test_refresh_rotates_token_and_revokes_the_old_one(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    await _register_and_return(uow, settings)
    login = LoginUseCase(
        uow, FakePasswordHasher(), FakeTokenSigner(), always_allow_rate_limiter(), settings
    )
    login_result = await login.execute(
        LoginRequest(
            email="jane@example.com",
            password="a-long-secure-password",
            tenant_id=None,
            ip_address="127.0.0.1",
            user_agent="pytest",
            device_label=None,
        )
    )

    refresh = RefreshTokenUseCase(uow, FakeTokenSigner(), FakeSessionRevocationCache(), settings)
    refresh_result = await refresh.execute(
        RefreshTokenRequest(
            refresh_token=login_result.refresh_token, ip_address=None, user_agent=None
        )
    )

    assert refresh_result.refresh_token != login_result.refresh_token
    original_token = uow.refresh_tokens.by_id
    assert any(t.revoked for t in original_token.values())


async def test_refresh_reuse_detection_revokes_the_whole_session(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    await _register_and_return(uow, settings)
    login = LoginUseCase(
        uow, FakePasswordHasher(), FakeTokenSigner(), always_allow_rate_limiter(), settings
    )
    login_result = await login.execute(
        LoginRequest(
            email="jane@example.com",
            password="a-long-secure-password",
            tenant_id=None,
            ip_address="127.0.0.1",
            user_agent="pytest",
            device_label=None,
        )
    )

    session_cache = FakeSessionRevocationCache()
    refresh = RefreshTokenUseCase(uow, FakeTokenSigner(), session_cache, settings)
    first_rotation = await refresh.execute(
        RefreshTokenRequest(
            refresh_token=login_result.refresh_token, ip_address=None, user_agent=None
        )
    )

    # Presenting the *original* (now-revoked) token again is reuse.
    with pytest.raises(RefreshTokenReuseDetectedError):
        await refresh.execute(
            RefreshTokenRequest(
                refresh_token=login_result.refresh_token, ip_address=None, user_agent=None
            )
        )

    # The session is now fully denylisted, so even the *latest* valid
    # rotation is unusable — reuse kills the whole family, not just the
    # replayed token.
    assert session_cache.denied  # non-empty
    session = uow.sessions.by_id[login_result.session_id]
    assert session.is_revoked is True
    assert first_rotation.refresh_token  # sanity: rotation did happen once


async def test_logout_is_a_noop_for_an_unknown_token(
    uow: FakeIdentityUnitOfWork, settings: Settings
) -> None:
    logout = LogoutUseCase(uow, FakeSessionRevocationCache(), settings)
    await logout.execute(LogoutRequest(refresh_token="not-a-real-token"))  # does not raise


async def test_logout_revokes_the_session(uow: FakeIdentityUnitOfWork, settings: Settings) -> None:
    await _register_and_return(uow, settings)
    login = LoginUseCase(
        uow, FakePasswordHasher(), FakeTokenSigner(), always_allow_rate_limiter(), settings
    )
    login_result = await login.execute(
        LoginRequest(
            email="jane@example.com",
            password="a-long-secure-password",
            tenant_id=None,
            ip_address="127.0.0.1",
            user_agent="pytest",
            device_label=None,
        )
    )

    session_cache = FakeSessionRevocationCache()
    logout = LogoutUseCase(uow, session_cache, settings)
    await logout.execute(LogoutRequest(refresh_token=login_result.refresh_token))

    session = uow.sessions.by_id[login_result.session_id]
    assert session.is_revoked is True
    assert login_result.session_id in session_cache.denied
