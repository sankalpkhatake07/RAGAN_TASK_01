"""Unit tests for `PasswordPolicy`."""

import pytest

from app.modules.identity.domain.entities import User
from app.modules.identity.domain.exceptions import PasswordPolicyViolationError
from app.modules.identity.domain.services.password_policy import PasswordPolicy
from app.modules.identity.domain.value_objects import EmailAddress, PlaintextPassword


def test_validate_for_registration_rejects_email_correlated_password() -> None:
    policy = PasswordPolicy()
    email = EmailAddress("janedoe@example.com")
    password = PlaintextPassword("janedoe-secret-1", min_length=12)

    with pytest.raises(PasswordPolicyViolationError):
        policy.validate_for_registration(password, email)


def test_validate_for_registration_accepts_unrelated_password() -> None:
    policy = PasswordPolicy()
    email = EmailAddress("janedoe@example.com")
    password = PlaintextPassword("correct-horse-battery-staple", min_length=12)

    policy.validate_for_registration(password, email)  # does not raise


def test_validate_for_reset_rejects_email_correlated_password() -> None:
    policy = PasswordPolicy()
    user = User(email="janedoe@example.com", display_name="Jane")
    password = PlaintextPassword("janedoe-new-secret", min_length=12)

    with pytest.raises(PasswordPolicyViolationError):
        policy.validate_for_reset(password, user)
