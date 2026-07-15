"""Unit tests for `app.modules.identity.domain.value_objects`."""

import pytest

from app.modules.identity.domain.exceptions import PasswordPolicyViolationError, WeakEmailError
from app.modules.identity.domain.value_objects import EmailAddress, PlaintextPassword


def test_email_address_normalizes_case() -> None:
    email = EmailAddress("User@Example.COM")
    assert str(email) == "User@example.com"


def test_email_address_rejects_invalid_format() -> None:
    with pytest.raises(WeakEmailError):
        EmailAddress("not-an-email")


def test_email_address_local_part() -> None:
    assert EmailAddress("jane.doe@example.com").local_part == "jane.doe"


def test_email_address_masked_never_reveals_full_address() -> None:
    masked = EmailAddress("jane.doe@example.com").masked
    assert masked == "j***@example.com"
    assert "jane.doe" not in masked


def test_plaintext_password_enforces_minimum_length() -> None:
    with pytest.raises(PasswordPolicyViolationError):
        PlaintextPassword("short", min_length=12)


def test_plaintext_password_accepts_long_enough_password() -> None:
    password = PlaintextPassword("a-sufficiently-long-password", min_length=12)
    assert password.value == "a-sufficiently-long-password"


def test_plaintext_password_correlates_with_email_local_part() -> None:
    password = PlaintextPassword("janedoe123456", min_length=12)
    email = EmailAddress("janedoe@example.com")
    assert password.correlates_with(email) is True


def test_plaintext_password_does_not_correlate_with_unrelated_email() -> None:
    password = PlaintextPassword("correct-horse-battery", min_length=12)
    email = EmailAddress("janedoe@example.com")
    assert password.correlates_with(email) is False


def test_plaintext_password_repr_never_leaks_value() -> None:
    password = PlaintextPassword("super-secret-password", min_length=12)
    assert "super-secret-password" not in repr(password)
