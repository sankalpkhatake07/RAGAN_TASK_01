"""Common request/response DTOs shared across future endpoints."""

from pydantic import BaseModel, ConfigDict, Field

from app.api.schemas.envelope import ResponseMeta
from app.core.constants import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from app.domain.enums import SortDirection


class PaginationParams(BaseModel):
    """Cursor-based pagination query parameters (API_SPEC.md §1)."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT)
    cursor: str | None = None
    sort: str | None = None
    sort_direction: SortDirection = SortDirection.DESCENDING


class PaginatedData[ItemT](BaseModel):
    """The `data` payload for a paginated list response."""

    model_config = ConfigDict(extra="forbid")

    items: list[ItemT]


class PaginatedMeta(ResponseMeta):
    """`ResponseMeta` plus the pagination cursor for a list response."""

    next_cursor: str | None = None
