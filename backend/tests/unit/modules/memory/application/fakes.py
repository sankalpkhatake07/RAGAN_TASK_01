"""In-memory fakes for Memory application-layer unit tests."""

from datetime import datetime
from types import TracebackType
from uuid import UUID

from app.modules.memory.application.dtos import ConversationContext
from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType


class FakeMemoryItemRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, MemoryItem] = {}

    async def get_by_id(self, entity_id: UUID) -> MemoryItem | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: MemoryItem) -> MemoryItem:
        self.by_id[entity.id] = entity
        return entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_for_conversation(
        self, conversation_id: UUID, *, memory_type: MemoryType | None = None
    ) -> list[MemoryItem]:
        items = [i for i in self.by_id.values() if i.conversation_id == conversation_id]
        if memory_type is not None:
            items = [i for i in items if i.memory_type is memory_type]
        return sorted(items, key=lambda i: i.sequence_number)

    async def delete_many(self, ids: list[UUID]) -> None:
        for entity_id in ids:
            self.by_id.pop(entity_id, None)

    async def delete_expired(self, *, before: datetime) -> int:
        expired = [
            i.id for i in self.by_id.values() if i.expires_at is not None and i.expires_at < before
        ]
        for entity_id in expired:
            self.by_id.pop(entity_id, None)
        return len(expired)


class FakeMemoryUnitOfWork:
    def __init__(self) -> None:
        self.memory_items = FakeMemoryItemRepository()
        self.committed = False

    async def __aenter__(self) -> "FakeMemoryUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass


class FakeMemoryContextCache:
    def __init__(self) -> None:
        self.store: dict[UUID, ConversationContext] = {}
        self.invalidated: list[UUID] = []

    async def get(self, conversation_id: UUID) -> ConversationContext | None:
        return self.store.get(conversation_id)

    async def set(self, context: ConversationContext) -> None:
        self.store[context.conversation_id] = context

    async def invalidate(self, conversation_id: UUID) -> None:
        self.invalidated.append(conversation_id)
        self.store.pop(conversation_id, None)
