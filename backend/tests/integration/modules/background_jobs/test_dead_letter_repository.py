"""Repository-level integration tests for `dead_letter_entries` against a
real Postgres (every migration applied) — CODING_STANDARDS.md §8.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.background_jobs.domain.entities import DeadLetterEntry
from app.modules.background_jobs.domain.enums import DeadLetterStatus
from app.modules.background_jobs.infrastructure.unit_of_work import BackgroundJobsUnitOfWork


async def test_dead_letter_entry_round_trips_through_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    entry = DeadLetterEntry(
        task_name="memory.expire_stale",
        payload={"foo": "bar"},
        error_message="boom",
        retry_count=3,
    )
    async with BackgroundJobsUnitOfWork(session_factory) as uow:
        await uow.dead_letters.add(entry)
        await uow.commit()

    async with BackgroundJobsUnitOfWork(session_factory) as uow:
        fetched = await uow.dead_letters.get_by_id(entry.id)
        assert fetched is not None
        assert fetched.task_name == "memory.expire_stale"
        assert fetched.payload == {"foo": "bar"}
        assert fetched.status is DeadLetterStatus.PENDING

        listed = await uow.dead_letters.list_all()
        assert any(e.id == entry.id for e in listed)

    await engine.dispose()


async def test_dead_letter_entry_save_persists_replay_state(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    entry = DeadLetterEntry(
        task_name="memory.expire_stale",
        payload={},
        error_message="boom",
        retry_count=1,
    )
    async with BackgroundJobsUnitOfWork(session_factory) as uow:
        await uow.dead_letters.add(entry)
        await uow.commit()

    actor_id = uuid4()
    async with BackgroundJobsUnitOfWork(session_factory) as uow:
        fetched = await uow.dead_letters.get_by_id(entry.id)
        assert fetched is not None
        fetched.mark_replayed(actor_id=actor_id)
        await uow.dead_letters.save(fetched)
        await uow.commit()

    async with BackgroundJobsUnitOfWork(session_factory) as uow:
        refetched = await uow.dead_letters.get_by_id(entry.id)
        assert refetched is not None
        assert refetched.status is DeadLetterStatus.REPLAYED
        assert refetched.replayed_by == actor_id
        assert refetched.replayed_at is not None

    await engine.dispose()
