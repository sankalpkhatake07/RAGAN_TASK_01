"""Unit tests for `app.api.exception_handlers`.

Regression coverage for the exact-type-vs-subclass mapping bug found in
code review: a business module subclassing `NotFoundError` (exactly the
pattern CODING_STANDARDS.md §5 tells them to use) must still resolve to
404, not fall through to 500.
"""

from fastapi import status

from app.api.exception_handlers import _status_code_for
from app.domain.exceptions import ConflictError, DomainError, NotFoundError, ValidationError


class _QuestionNotFoundError(NotFoundError):
    """A representative future-module subclass, per CODING_STANDARDS.md §5."""


def test_exact_type_maps_to_its_status_code() -> None:
    assert _status_code_for(NotFoundError("missing")) == status.HTTP_404_NOT_FOUND
    assert _status_code_for(ConflictError("conflict")) == status.HTTP_409_CONFLICT
    assert _status_code_for(ValidationError("bad input")) == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_subclass_of_a_known_exception_inherits_its_status_code() -> None:
    error = _QuestionNotFoundError("question 123 not found")
    assert _status_code_for(error) == status.HTTP_404_NOT_FOUND


def test_unmapped_domain_error_falls_back_to_500() -> None:
    class _SomeUnmappedError(DomainError):
        pass

    assert _status_code_for(_SomeUnmappedError("boom")) == status.HTTP_500_INTERNAL_SERVER_ERROR
