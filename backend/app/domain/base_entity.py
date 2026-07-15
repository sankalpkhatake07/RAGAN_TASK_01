"""Base domain entity and aggregate-root marker.

Plain Python dataclasses, not Pydantic models — Pydantic stays at the
API/infrastructure boundary per CODING_STANDARDS.md §11.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.shared.utils.datetime_utils import utc_now
from app.shared.utils.id_utils import generate_entity_id


@dataclass(kw_only=True)
class BaseEntity:
    """Common identity and audit fields shared by every domain entity."""

    id: UUID = field(default_factory=generate_entity_id)
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def touch(self) -> None:
        """Update the `updated_at` timestamp to the current time.

        Called by domain services after a mutation, rather than each
        service reimplementing "now" logic inline.
        """

        self.updated_at = utc_now()


@dataclass(kw_only=True)
class AggregateRoot(BaseEntity):
    """Marker base class for entities that are the consistency boundary of
    a repository (CODING_STANDARDS.md §14: one repository per aggregate root).
    """
