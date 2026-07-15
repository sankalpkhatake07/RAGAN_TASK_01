"""Unit tests for password-reset use cases."""

import pytest

from app.core.config import Settings
from app.modules.identity.application.dtos import RequestPasswordResetRequest, ResetPasswordRequest
from app.modules.identity.application.use_cases.password_reset_use_cases import (
    RequestPasswordResetUseCase,
    ResetPasswordUseCase,
)
from app.modules.identity.domain.entities import PasswordResetToken, Session, User
from app.modules.identity.domain.exceptions import InvalidTokenError, PasswordPolicyViolationError
from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)
from app.shared.utils.datetime_utils import utc_now
from tests.unit.modules.identity.application.fakes import (
    FakeEmailSender,
    FakeIdentityUnitOfWork,
    FakePasswordHasher,
    FakeSessionRevocationCache,
)


async def test_request_password_reset_sends_email_for_known_user(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[user.id] = user
    email_sender = FakeEmailSender()

    use_case = RequestPasswordResetUseCase(uow, email_sender, settings)
    await use_case.execute(RequestPasswordResetRequest(email="jane@example.com", tenant_id=None))

    assert len(email_sender.reset_emails) == 1


async def test_request_password_reset_is_silent_for_unknown_email(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    email_sender = FakeEmailSender()

    use_case = RequestPasswordResetUseCase(uow, email_sender, settings)
    # Does not raise — must not disclose whether the account exists.
    await use_case.execute(RequestPasswordResetRequest(email="nobody@example.com", tenant_id=None))

    assert email_sender.reset_emails == []


async def test_reset_password_updates_hash_and_revokes_sessions(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    password_hasher = FakePasswordHasher()
    user = User(
        email="jane@example.com", display_name="Jane", password_hash=password_hasher.hash("old")
    )
    uow.users.by_id[user.id] = user
    session = Session(user_id=user.id)
    uow.sessions.by_id[session.id] = session

    raw_token = generate_opaque_token()
    token = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=utc_now().replace(year=utc_now().year + 1),
    )
    uow.password_reset_tokens.by_id[token.id] = token

    session_cache = FakeSessionRevocationCache()
    use_case = ResetPasswordUseCase(uow, password_hasher, session_cache, settings)
    await use_case.execute(
        ResetPasswordRequest(token=raw_token, new_password="a-brand-new-secure-password")
    )

    assert password_hasher.verify("a-brand-new-secure-password", user.password_hash) is True
    assert token.is_used is True
    assert session.is_revoked is True
    assert session.id in session_cache.denied


async def test_reset_password_rejects_invalid_token(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    use_case = ResetPasswordUseCase(
        uow, FakePasswordHasher(), FakeSessionRevocationCache(), settings
    )

    with pytest.raises(InvalidTokenError):
        await use_case.execute(
            ResetPasswordRequest(token="not-a-real-token", new_password="a-secure-password-1")
        )


async def test_reset_password_enforces_password_policy(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[user.id] = user
    raw_token = generate_opaque_token()
    token = PasswordResetToken(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=utc_now().replace(year=utc_now().year + 1),
    )
    uow.password_reset_tokens.by_id[token.id] = token

    use_case = ResetPasswordUseCase(
        uow, FakePasswordHasher(), FakeSessionRevocationCache(), settings
    )
    with pytest.raises(PasswordPolicyViolationError):
        await use_case.execute(ResetPasswordRequest(token=raw_token, new_password="short"))
