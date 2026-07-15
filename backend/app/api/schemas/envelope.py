"""Standard response envelope, per API_SPEC.md §1.

Every successful response is `{"data": ..., "meta": {...}}`; every error
response is `{"error": {...}}`. This module is the single definition of
both shapes — no router hand-builds a response dict.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict


class ResponseMeta(BaseModel):
    """Envelope metadata attached to every successful response."""

    model_config = ConfigDict(extra="forbid")

    correlation_id: str
    request_id: str


class ResponseEnvelope[DataT](BaseModel):
    """Standard success envelope: `{"data": ..., "meta": {...}}`."""

    model_config = ConfigDict(extra="forbid")

    data: DataT
    meta: ResponseMeta


class ErrorDetail(BaseModel):
    """A single structured error detail (e.g., one field-validation failure)."""

    model_config = ConfigDict(extra="forbid")

    field: str | None = None
    message: str
    context: dict[str, Any] = {}


class ErrorBody(BaseModel):
    """The `error` object inside an error envelope."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: list[ErrorDetail] = []
    correlation_id: str


class ErrorEnvelope(BaseModel):
    """Standard error envelope: `{"error": {...}}`."""

    model_config = ConfigDict(extra="forbid")

    error: ErrorBody
