"""Retrieval domain exceptions."""

from app.domain.exceptions import NotFoundError


class SearchQueryNotFoundError(NotFoundError):
    code = "SEARCH_QUERY_NOT_FOUND"
