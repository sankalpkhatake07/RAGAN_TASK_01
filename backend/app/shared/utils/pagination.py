"""Opaque cursor encoding/decoding for cursor-based pagination.

Per API_SPEC.md §1, pagination cursors are opaque to the client. This
module is the single place that decides what's inside the opaque token
(currently a base64-encoded UTF-8 string) so callers never encode/decode
ad hoc.
"""

import base64
import binascii

from app.domain.exceptions import ValidationError


def encode_cursor(raw_value: str) -> str:
    """Encode a raw sort-key value into an opaque pagination cursor."""

    return base64.urlsafe_b64encode(raw_value.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> str:
    """Decode an opaque pagination cursor back to its raw sort-key value.

    Raises `ValidationError` for a malformed/tampered cursor rather than
    letting a `binascii.Error` propagate as an unhandled 500.
    """

    try:
        return base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ValidationError(f"Invalid pagination cursor: {cursor!r}") from exc
