"""Unit tests for `app.domain.value_objects.CorrelationId`."""

from uuid import UUID

import pytest

from app.domain.value_objects import CorrelationId


def test_new_correlation_id_generates_valid_uuid() -> None:
    correlation_id = CorrelationId.new()
    assert isinstance(correlation_id.value, UUID)


def test_parse_accepts_valid_uuid_string() -> None:
    raw = "123e4567-e89b-12d3-a456-426614174000"
    correlation_id = CorrelationId.parse(raw)
    assert str(correlation_id) == raw


def test_parse_rejects_invalid_uuid_string() -> None:
    with pytest.raises(ValueError):
        CorrelationId.parse("not-a-uuid")


def test_correlation_ids_are_equal_by_value() -> None:
    raw = "123e4567-e89b-12d3-a456-426614174000"
    assert CorrelationId.parse(raw) == CorrelationId.parse(raw)
