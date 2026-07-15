"""Unit tests for the Identity exception hierarchy's HTTP-status implications.

Verifies the 401-vs-403 split introduced in Milestone 2 (fixing the
Milestone 1 gap where `AuthorizationError` conflated "not authenticated"
with "authenticated but forbidden") is applied correctly per exception.
"""

from app.domain.exceptions import AuthenticationError, AuthorizationError
from app.modules.identity.domain.exceptions import (
    AccountLockedError,
    EmailNotVerifiedError,
    InsufficientPermissionError,
    InvalidAccessTokenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RefreshTokenReuseDetectedError,
)


def test_invalid_credentials_is_an_authentication_error() -> None:
    assert isinstance(InvalidCredentialsError("x"), AuthenticationError)
    assert not isinstance(InvalidCredentialsError("x"), AuthorizationError)


def test_account_locked_is_an_authentication_error() -> None:
    error = AccountLockedError("x", retry_after_seconds=60)
    assert isinstance(error, AuthenticationError)
    assert error.retry_after_seconds == 60


def test_invalid_access_token_is_an_authentication_error() -> None:
    assert isinstance(InvalidAccessTokenError("x"), AuthenticationError)


def test_invalid_refresh_token_is_an_authentication_error() -> None:
    assert isinstance(InvalidRefreshTokenError("x"), AuthenticationError)


def test_refresh_token_reuse_is_an_authentication_error() -> None:
    assert isinstance(RefreshTokenReuseDetectedError("x"), AuthenticationError)


def test_insufficient_permission_is_an_authorization_error() -> None:
    assert isinstance(InsufficientPermissionError("x"), AuthorizationError)
    assert not isinstance(InsufficientPermissionError("x"), AuthenticationError)


def test_email_not_verified_is_an_authorization_error() -> None:
    assert isinstance(EmailNotVerifiedError("x"), AuthorizationError)
