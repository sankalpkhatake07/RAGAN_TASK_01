"""Unit tests for opaque token generation/hashing."""

from app.modules.identity.infrastructure.opaque_tokens import (
    generate_opaque_token,
    hash_opaque_token,
)


def test_generated_tokens_are_unique() -> None:
    assert generate_opaque_token() != generate_opaque_token()


def test_hash_is_deterministic() -> None:
    token = generate_opaque_token()
    assert hash_opaque_token(token) == hash_opaque_token(token)


def test_hash_differs_for_different_tokens() -> None:
    assert hash_opaque_token(generate_opaque_token()) != hash_opaque_token(generate_opaque_token())


def test_hash_is_not_the_raw_token() -> None:
    token = generate_opaque_token()
    assert hash_opaque_token(token) != token


def test_hash_is_a_sha256_hex_digest() -> None:
    digest = hash_opaque_token("some-token")
    assert len(digest) == 64
    int(digest, 16)  # raises if not valid hex
