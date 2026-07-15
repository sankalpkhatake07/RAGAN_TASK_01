"""Unit tests for `Argon2idPasswordHasher`.

No external dependency needed (pure CPU-bound crypto), unlike the
DB/Redis/Qdrant adapters Milestone 1 established the integration-test
convention for — this genuinely belongs as a unit test.
"""

from app.modules.identity.infrastructure.password_hasher import Argon2idPasswordHasher


def test_hash_produces_argon2id_encoded_string() -> None:
    hasher = Argon2idPasswordHasher()
    result = hasher.hash("correct-horse-battery-staple")
    assert result.startswith("$argon2id$")


def test_verify_accepts_matching_password() -> None:
    hasher = Argon2idPasswordHasher()
    password_hash = hasher.hash("correct-horse-battery-staple")
    assert hasher.verify("correct-horse-battery-staple", password_hash) is True


def test_verify_rejects_wrong_password() -> None:
    hasher = Argon2idPasswordHasher()
    password_hash = hasher.hash("correct-horse-battery-staple")
    assert hasher.verify("wrong-password", password_hash) is False


def test_hash_is_salted_and_nondeterministic() -> None:
    hasher = Argon2idPasswordHasher()
    first = hasher.hash("same-password")
    second = hasher.hash("same-password")
    assert first != second


def test_needs_rehash_is_false_for_current_parameters() -> None:
    hasher = Argon2idPasswordHasher()
    password_hash = hasher.hash("correct-horse-battery-staple")
    assert hasher.needs_rehash(password_hash) is False
