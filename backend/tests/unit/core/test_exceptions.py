"""Unit tests for `app.domain.exceptions`."""

from app.domain.exceptions import (
    ConflictError,
    DomainError,
    NotFoundError,
    RateLimitedError,
    ValidationError,
)


def test_domain_error_carries_default_code() -> None:
    error = DomainError("something went wrong")
    assert error.code == "DOMAIN_ERROR"
    assert error.message == "something went wrong"
    assert error.details == []


def test_not_found_error_has_specific_code() -> None:
    error = NotFoundError("question not found")
    assert error.code == "NOT_FOUND"


def test_validation_error_carries_details() -> None:
    error = ValidationError("bad input", details=[{"field": "text", "message": "required"}])
    assert error.code == "VALIDATION_ERROR"
    assert error.details == [{"field": "text", "message": "required"}]


def test_conflict_error_has_specific_code() -> None:
    assert ConflictError("duplicate").code == "CONFLICT"


def test_rate_limited_error_carries_retry_after() -> None:
    error = RateLimitedError("too many requests", retry_after_seconds=30)
    assert error.code == "RATE_LIMITED"
    assert error.retry_after_seconds == 30
