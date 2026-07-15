"""Repository port for the `MemoryItem` aggregate."""

from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType


class MemoryItemRepositoryPort(RepositoryPort[MemoryItem]):
    @abstractmethod
    async def list_for_conversation(
        self, conversation_id: UUID, *, memory_type: MemoryType | None = None
    ) -> list[MemoryItem]:
        """Every item for a conversation, oldest first by `sequence_number`,
        optionally filtered to one `memory_type`."""

    @abstractmethod
    async def delete_many(self, ids: list[UUID]) -> None:
        """Remove specific items — used after compression folds a batch of
        short-term turns into one long-term summary."""

    @abstractmethod
    async def delete_expired(self, *, before: datetime) -> int:
        """Delete every item whose `expires_at` has passed; returns the
        count removed (the cleanup-sweep entry point, `DATABASE.md`'s
        `expires_at` index on `memory_items`)."""

    @abstractmethod
    async def count_by_type_since(self, *, since: datetime) -> dict[str, int]:
        """Counts grouped by `memory_type` — Analytics' Memory Metrics
        metric (Milestone 12), published for `app.modules.analytics`."""
