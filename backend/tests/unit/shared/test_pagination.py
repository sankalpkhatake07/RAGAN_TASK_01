"""Unit tests for `app.shared.utils.pagination`."""

import pytest

from app.domain.exceptions import ValidationError
from app.shared.utils.pagination import decode_cursor, encode_cursor


def test_encode_decode_round_trip() -> None:
    original = "2026-07-07T12:00:00+00:00|question-id-123"
    cursor = encode_cursor(original)
    assert decode_cursor(cursor) == original


def test_encoded_cursor_is_opaque() -> None:
    cursor = encode_cursor("some-sort-key")
    assert cursor != "some-sort-key"


def test_decode_rejects_malformed_cursor() -> None:
    with pytest.raises(ValidationError):
        decode_cursor("%%%not-base64%%%")
