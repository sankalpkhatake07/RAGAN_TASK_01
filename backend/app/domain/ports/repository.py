"""Generic repository port.

Concrete aggregate repositories (added by future business modules) extend
this with domain-meaningful methods (`get_active_conversation(user_id)`),
per CODING_STANDARDS.md §14 — this port only defines the primitive
operations every aggregate repository needs, not a generic CRUD facade to
be used as-is by application services.
"""

from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.base_entity import BaseEntity


class RepositoryPort[EntityT: BaseEntity](ABC):
    """Primitive persistence operations for a single aggregate root type."""

    @abstractmethod
    async def get_by_id(self, entity_id: UUID) -> EntityT | None:
        """Return the entity with the given ID, or `None` if it doesn't exist."""

    @abstractmethod
    async def add(self, entity: EntityT) -> EntityT:
        """Persist a new entity and return it."""

    @abstractmethod
    async def delete(self, entity_id: UUID) -> None:
        """Remove the entity with the given ID.

        Concrete implementations for soft-deletable aggregates
        (DATABASE.md §6) override this to set `deleted_at` rather than
        issuing a hard delete.
        """
