"""Unit tests for email-verification use cases."""

import pytest

from app.core.config import Settings
from app.modules.identity.application.dtos import (
    RequestEmailVerificationRequest,
    VerifyEmailRequest,
)
from app.modules.identity.application.use_cases.verification_use_cases import (
    RequestEmailVerificationUseCase,
    VerifyEmailUseCase,
)
from app.modules.identity.domain.entities import EmailVerificationToken, User
from app.modules.identity.domain.exceptions import InvalidTokenError, UserNotFoundError
from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)
from app.shared.utils.datetime_utils import utc_now
from tests.unit.modules.identity.application.fakes import FakeEmailSender, FakeIdentityUnitOfWork


async def test_request_email_verification_sends_email_for_unverified_user(
    settings: Settings,
) -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[user.id] = user
    email_sender = FakeEmailSender()

    use_case = RequestEmailVerificationUseCase(uow, email_sender, settings)
    await use_case.execute(RequestEmailVerificationRequest(user_id=user.id))

    assert len(email_sender.verification_emails) == 1
    assert uow.committed is True


async def test_request_email_verification_is_a_noop_for_already_verified_user(
    settings: Settings,
) -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    user.mark_email_verified()
    uow.users.by_id[user.id] = user
    email_sender = FakeEmailSender()

    use_case = RequestEmailVerificationUseCase(uow, email_sender, settings)
    await use_case.execute(RequestEmailVerificationRequest(user_id=user.id))

    assert email_sender.verification_emails == []


async def test_request_email_verification_raises_for_unknown_user(settings: Settings) -> None:
    uow = FakeIdentityUnitOfWork()
    use_case = RequestEmailVerificationUseCase(uow, FakeEmailSender(), settings)

    from uuid import uuid4

    with pytest.raises(UserNotFoundError):
        await use_case.execute(RequestEmailVerificationRequest(user_id=uuid4()))


async def test_verify_email_activates_the_user() -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[user.id] = user
    raw_token = generate_opaque_token()
    token = EmailVerificationToken(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=utc_now().replace(year=utc_now().year + 1),
    )
    uow.email_verification_tokens.by_id[token.id] = token

    use_case = VerifyEmailUseCase(uow)
    await use_case.execute(VerifyEmailRequest(token=raw_token))

    assert user.is_email_verified is True
    assert token.is_used is True


async def test_verify_email_rejects_unknown_token() -> None:
    uow = FakeIdentityUnitOfWork()
    use_case = VerifyEmailUseCase(uow)

    with pytest.raises(InvalidTokenError):
        await use_case.execute(VerifyEmailRequest(token="not-a-real-token"))


async def test_verify_email_rejects_already_used_token() -> None:
    uow = FakeIdentityUnitOfWork()
    user = User(email="jane@example.com", display_name="Jane")
    uow.users.by_id[user.id] = user
    raw_token = generate_opaque_token()
    token = EmailVerificationToken(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=utc_now().replace(year=utc_now().year + 1),
    )
    token.mark_used()
    uow.email_verification_tokens.by_id[token.id] = token

    use_case = VerifyEmailUseCase(uow)
    with pytest.raises(InvalidTokenError):
        await use_case.execute(VerifyEmailRequest(token=raw_token))
