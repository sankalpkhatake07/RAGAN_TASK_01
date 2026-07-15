"""Dead Letter Queue use cases (Milestone 13). `RecordDeadLetterUseCase`
is called by `app.infrastructure.queue.celery_task_runner` when a Celery
task exhausts its own bounded retries; `ReplayDeadLetterUseCase` re-
enqueues the original task via the same `QueuePort` every other module
already depends on — replaying never bypasses the normal task-dispatch
path.
"""

from app.application.use_case import UseCase
from app.domain.ports.queue_port import QueuePort
from app.modules.background_jobs.application.dtos import (
    DeadLetterEntrySummary,
    ListDeadLettersRequest,
    RecordDeadLetterRequest,
    ReplayDeadLetterRequest,
)
from app.modules.background_jobs.domain.entities import DeadLetterEntry
from app.modules.background_jobs.domain.exceptions import DeadLetterEntryNotFoundError
from app.modules.background_jobs.infrastructure.unit_of_work import BackgroundJobsUnitOfWork


def _to_summary(entry: DeadLetterEntry) -> DeadLetterEntrySummary:
    return DeadLetterEntrySummary(
        id=entry.id,
        task_name=entry.task_name,
        payload=entry.payload,
        error_message=entry.error_message,
        retry_count=entry.retry_count,
        status=entry.status,
        replayed_at=entry.replayed_at,
        created_at=entry.created_at,
    )


class RecordDeadLetterUseCase(UseCase[RecordDeadLetterRequest, DeadLetterEntrySummary]):
    def __init__(self, uow: BackgroundJobsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: RecordDeadLetterRequest) -> DeadLetterEntrySummary:
        entry = DeadLetterEntry(
            task_name=request.task_name,
            payload=request.payload,
            error_message=request.error_message,
            retry_count=request.retry_count,
        )
        async with self._uow:
            await self._uow.dead_letters.add(entry)
            await self._uow.commit()
        return _to_summary(entry)


class ListDeadLettersUseCase(UseCase[ListDeadLettersRequest, list[DeadLetterEntrySummary]]):
    def __init__(self, uow: BackgroundJobsUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListDeadLettersRequest) -> list[DeadLetterEntrySummary]:
        async with self._uow:
            entries = await self._uow.dead_letters.list_all(
                limit=request.limit, offset=request.offset
            )
            return [_to_summary(e) for e in entries]


class ReplayDeadLetterUseCase(UseCase[ReplayDeadLetterRequest, DeadLetterEntrySummary]):
    def __init__(self, uow: BackgroundJobsUnitOfWork, queue: QueuePort) -> None:
        self._uow = uow
        self._queue = queue

    async def execute(self, request: ReplayDeadLetterRequest) -> DeadLetterEntrySummary:
        async with self._uow:
            entry = await self._uow.dead_letters.get_by_id(request.entry_id)
            if entry is None:
                raise DeadLetterEntryNotFoundError(
                    f"Dead letter entry {request.entry_id} not found"
                )
            entry.mark_replayed(actor_id=request.actor_id)
            await self._uow.dead_letters.save(entry)
            await self._uow.commit()

        await self._queue.enqueue(entry.task_name, entry.payload)
        return _to_summary(entry)
