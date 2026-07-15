"""Unit tests for `app.application.dto`."""

from app.application.dto import PageRequest, PageResult
from app.domain.enums import SortDirection


def test_page_request_defaults_to_descending_sort() -> None:
    request = PageRequest(limit=20)
    assert request.sort_direction == SortDirection.DESCENDING
    assert request.cursor is None


def test_page_request_is_immutable() -> None:
    request = PageRequest(limit=20)
    try:
        request.limit = 50  # type: ignore[misc]
        raised = False
    except AttributeError:
        raised = True
    assert raised


def test_page_result_holds_items_and_cursor() -> None:
    result: PageResult[str] = PageResult(items=["a", "b"], next_cursor="abc")
    assert result.items == ["a", "b"]
    assert result.next_cursor == "abc"
