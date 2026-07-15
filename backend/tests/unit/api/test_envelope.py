"""Unit tests for `app.api.schemas.envelope`."""

import pytest
from pydantic import ValidationError

from app.api.schemas.envelope import ErrorBody, ErrorEnvelope, ResponseEnvelope, ResponseMeta


def test_response_envelope_serializes_generic_data() -> None:
    envelope = ResponseEnvelope[dict[str, str]](
        data={"key": "value"},
        meta=ResponseMeta(correlation_id="corr-1", request_id="req-1"),
    )
    dumped = envelope.model_dump(mode="json")
    assert dumped["data"] == {"key": "value"}
    assert dumped["meta"]["correlation_id"] == "corr-1"


def test_response_envelope_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ResponseEnvelope[dict[str, str]](
            data={"key": "value"},
            meta=ResponseMeta(correlation_id="corr-1", request_id="req-1"),
            unexpected="nope",  # type: ignore[call-arg]
        )


def test_error_envelope_shape() -> None:
    envelope = ErrorEnvelope(
        error=ErrorBody(code="NOT_FOUND", message="missing", correlation_id="corr-2")
    )
    dumped = envelope.model_dump(mode="json")
    assert dumped["error"]["code"] == "NOT_FOUND"
    assert dumped["error"]["details"] == []
