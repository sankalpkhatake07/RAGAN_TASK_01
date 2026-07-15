"""Unit tests for Identity domain entities' pure state-transition logic."""

import time
from datetime import timedelta
from uuid import uuid4

from app.modules.identity.domain.entities import Session, User
from app.modules.identity.domain.enums import UserStatus


def _user() -> User:
    return User(email="jane@example.com", display_name="Jane")


def test_new_user_starts_pending_verification() -> None:
    user = _user()
    assert user.status == UserStatus.PENDING_VERIFICATION
    assert user.is_email_verified is False


def test_register_failed_login_increments_counter() -> None:
    user = _user()
    locked = user.register_failed_login(max_attempts=5, lockout_duration=timedelta(minutes=15))
    assert user.failed_login_attempts == 1
    assert locked is False


def test_register_failed_login_locks_account_at_threshold() -> None:
    user = _user()
    for _ in range(4):
        user.register_failed_login(max_attempts=5, lockout_duration=timedelta(minutes=15))
    locked = user.register_failed_login(max_attempts=5, lockout_duration=timedelta(minutes=15))

    assert locked is True
    assert user.status == UserStatus.LOCKED
    assert user.is_locked() is True


def test_register_successful_login_resets_lockout_state() -> None:
    user = _user()
    for _ in range(5):
        user.register_failed_login(max_attempts=5, lockout_duration=timedelta(minutes=15))
    assert user.is_locked() is True

    user.register_successful_login()

    assert user.failed_login_attempts == 0
    assert user.locked_until is None
    assert user.status == UserStatus.ACTIVE
    assert user.is_locked() is False


def test_mark_email_verified_activates_pending_user() -> None:
    user = _user()
    user.mark_email_verified()
    assert user.status == UserStatus.ACTIVE
    assert user.is_email_verified is True


def test_mark_email_verified_does_not_reactivate_a_locked_user() -> None:
    user = _user()
    for _ in range(5):
        user.register_failed_login(max_attempts=5, lockout_duration=timedelta(minutes=15))
    user.mark_email_verified()
    assert user.status == UserStatus.LOCKED


def test_session_revoke_is_idempotent() -> None:
    session = Session(user_id=uuid4())
    session.revoke()
    first_revoked_at = session.revoked_at
    session.revoke()
    assert session.revoked_at == first_revoked_at


def test_session_touch_activity_advances_last_seen_at() -> None:
    session = Session(user_id=uuid4())
    original = session.last_seen_at
    time.sleep(0.01)
    session.touch_activity()
    assert session.last_seen_at > original


def test_session_has_not_exceeded_absolute_lifetime_when_new() -> None:
    session = Session(user_id=uuid4())
    assert session.has_exceeded_absolute_lifetime(max_lifetime=timedelta(days=90)) is False


def test_session_has_exceeded_absolute_lifetime_when_old() -> None:
    session = Session(user_id=uuid4())
    assert session.has_exceeded_absolute_lifetime(max_lifetime=timedelta(seconds=0)) is True
