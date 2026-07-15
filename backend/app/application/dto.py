"""Shared application-layer DTOs.

Plain dataclasses, not Pydantic models — Pydantic stays at the API
boundary (CODING_STANDARDS.md §11). These are generic shapes reused by
future use cases; business-specific request/response DTOs belong to the
module that owns that use case.
"""

from dataclasses import dataclass

from app.domain.enums import SortDirection


@dataclass(frozen=True, slots=True)
class PageRequest:
    """Cursor-based pagination input, mirroring API_SPEC.md §1's pagination convention."""

    limit: int
    cursor: str | None = None
    sort_field: str | None = None
    sort_direction: SortDirection = SortDirection.DESCENDING


@dataclass(frozen=True, slots=True)
class PageResult[ItemT]:
    """Cursor-based pagination output."""

    items: list[ItemT]
    next_cursor: str | None
