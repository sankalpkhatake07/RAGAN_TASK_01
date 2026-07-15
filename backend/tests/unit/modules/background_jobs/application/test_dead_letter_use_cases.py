"""Unit tests for the Dead Letter Queue use cases (Milestone 13) —
`RecordDeadLetterUseCase`, `ListDeadLettersUseCase`, `ReplayDeadLetterUseCase`.
"""

from uuid import uuid4

import pytest

from app.modules.background_jobs.application.dtos import (
    ListDeadLettersRequest,
    RecordDeadLetterRequest,
    ReplayDeadLetterRequest,
)
from app.modules.background_jobs.application.use_cases.dead_letter_use_cases import (
    ListDeadLettersUseCase,
    RecordDeadLetterUseCase,
    ReplayDeadLetterUseCase,
)
from app.modules.background_jobs.domain.entities import DeadLetterEntry
from app.modules.background_jobs.domain.enums import DeadLetterStatus
from app.modules.background_jobs.domain.exceptions import DeadLetterEntryNotFoundError
from tests.unit.modules.background_jobs.application.fakes import (
    FakeBackgroundJobsUnitOfWork,
    FakeQueuePort,
)


async def test_record_dead_letter_persists_pending_entry() -> None:
    uow = FakeBackgroundJobsUnitOfWork()
    use_case = RecordDeadLetterUseCase(uow)

    summary = await use_case.execute(
        RecordDeadLetterRequest(
            task_name="memory.expire_stale",
            payload={"foo": "bar"},
            error_message="boom",
            retry_count=3,
        )
    )

    assert summary.task_name == "memory.expire_stale"
    assert summary.status is DeadLetterStatus.PENDING
    assert summary.id in uow.dead_letters.by_id


async def test_list_dead_letters_returns_newest_first() -> None:
    uow = FakeBackgroundJobsUnitOfWork()
    older = DeadLetterEntry(task_name="a", payload={}, error_message="e1", retry_count=1)
    newer = DeadLetterEntry(task_name="b", payload={}, error_message="e2", retry_count=1)
    # Force a deterministic, unambiguous ordering regardless of clock resolution.
    older.created_at = older.created_at.replace(microsecond=0)
    newer.created_at = older.created_at.replace(microsecond=1000)
    await uow.dead_letters.add(older)
    await uow.dead_letters.add(newer)
    use_case = ListDeadLettersUseCase(uow)

    results = await use_case.execute(ListDeadLettersRequest(limit=20, offset=0))

    assert [r.task_name for r in results] == ["b", "a"]


async def test_replay_dead_letter_marks_replayed_and_reenqueues() -> None:
    uow = FakeBackgroundJobsUnitOfWork()
    queue = FakeQueuePort()
    entry = DeadLetterEntry(
        task_name="memory.expire_stale",
        payload={"foo": "bar"},
        error_message="boom",
        retry_count=3,
    )
    await uow.dead_letters.add(entry)
    use_case = ReplayDeadLetterUseCase(uow, queue)
    actor_id = uuid4()

    summary = await use_case.execute(ReplayDeadLetterRequest(entry_id=entry.id, actor_id=actor_id))

    assert summary.status is DeadLetterStatus.REPLAYED
    assert queue.enqueued == [("memory.expire_stale", {"foo": "bar"})]
    assert uow.dead_letters.by_id[entry.id].status is DeadLetterStatus.REPLAYED


async def test_replay_dead_letter_raises_not_found_for_unknown_id() -> None:
    uow = FakeBackgroundJobsUnitOfWork()
    queue = FakeQueuePort()
    use_case = ReplayDeadLetterUseCase(uow, queue)

    with pytest.raises(DeadLetterEntryNotFoundError):
        await use_case.execute(ReplayDeadLetterRequest(entry_id=uuid4(), actor_id=uuid4()))

    assert queue.enqueued == []
