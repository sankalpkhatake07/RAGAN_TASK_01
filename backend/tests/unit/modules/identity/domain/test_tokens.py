"""Unit tests for `RefreshToken`/`EmailVerificationToken`/`PasswordResetToken`."""

from datetime import timedelta
from uuid import uuid4

from app.modules.identity.domain.entities import EmailVerificationToken, RefreshToken
from app.shared.utils.datetime_utils import utc_now


def test_refresh_token_is_expired_when_past_expiry() -> None:
    token = RefreshToken(
        user_id=uuid4(),
        session_id=uuid4(),
        token_hash="hash",
        expires_at=utc_now() - timedelta(seconds=1),
    )
    assert token.is_expired is True


def test_refresh_token_is_not_expired_when_future() -> None:
    token = RefreshToken(
        user_id=uuid4(),
        session_id=uuid4(),
        token_hash="hash",
        expires_at=utc_now() + timedelta(days=1),
    )
    assert token.is_expired is False


def test_refresh_token_revoke_sets_flag() -> None:
    token = RefreshToken(
        user_id=uuid4(),
        session_id=uuid4(),
        token_hash="hash",
        expires_at=utc_now() + timedelta(days=1),
    )
    token.revoke()
    assert token.revoked is True


def test_verification_token_is_valid_when_fresh() -> None:
    token = EmailVerificationToken(
        user_id=uuid4(), token_hash="hash", expires_at=utc_now() + timedelta(hours=1)
    )
    assert token.is_valid is True


def test_verification_token_is_invalid_when_expired() -> None:
    token = EmailVerificationToken(
        user_id=uuid4(), token_hash="hash", expires_at=utc_now() - timedelta(seconds=1)
    )
    assert token.is_valid is False


def test_verification_token_is_invalid_once_used() -> None:
    token = EmailVerificationToken(
        user_id=uuid4(), token_hash="hash", expires_at=utc_now() + timedelta(hours=1)
    )
    token.mark_used()
    assert token.is_used is True
    assert token.is_valid is False
