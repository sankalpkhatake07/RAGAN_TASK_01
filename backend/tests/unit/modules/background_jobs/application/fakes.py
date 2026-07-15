"""In-memory fakes for Background Jobs (DLQ) application-layer unit tests."""

from types import TracebackType
from typing import Any
from uuid import UUID

from app.modules.background_jobs.domain.entities import DeadLetterEntry


class FakeDeadLetterEntryRepository:
    def __init__(self) -> None:
        self.by_id: dict[UUID, DeadLetterEntry] = {}

    async def get_by_id(self, entity_id: UUID) -> DeadLetterEntry | None:
        return self.by_id.get(entity_id)

    async def add(self, entity: DeadLetterEntry) -> DeadLetterEntry:
        self.by_id[entity.id] = entity
        return entity

    async def save(self, entity: DeadLetterEntry) -> None:
        self.by_id[entity.id] = entity

    async def delete(self, entity_id: UUID) -> None:
        self.by_id.pop(entity_id, None)

    async def list_all(self, *, limit: int = 20, offset: int = 0) -> list[DeadLetterEntry]:
        results = sorted(self.by_id.values(), key=lambda e: e.created_at, reverse=True)
        return results[offset : offset + limit]


class FakeBackgroundJobsUnitOfWork:
    def __init__(self) -> None:
        self.dead_letters = FakeDeadLetterEntryRepository()

    async def __aenter__(self) -> "FakeBackgroundJobsUnitOfWork":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        pass

    async def rollback(self) -> None:
        pass


class FakeQueuePort:
    def __init__(self) -> None:
        self.enqueued: list[tuple[str, dict[str, Any]]] = []

    async def enqueue(self, task_name: str, payload: dict[str, Any]) -> None:
        self.enqueued.append((task_name, payload))
