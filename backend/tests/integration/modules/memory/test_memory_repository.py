"""Repository-level integration tests for `memory_items` against a real
Postgres (every migration applied) — CODING_STANDARDS.md §8.
"""

from datetime import timedelta
from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType, TurnRole
from app.modules.memory.infrastructure.unit_of_work import MemoryUnitOfWork
from app.shared.utils.datetime_utils import utc_now


async def test_memory_item_round_trips_through_postgres(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    conversation_id = uuid4()
    item = MemoryItem(
        conversation_id=conversation_id,
        user_id=uuid4(),
        memory_type=MemoryType.SHORT_TERM_TURN,
        content="What is a derivative?",
        role=TurnRole.USER,
        sequence_number=0,
    )
    async with MemoryUnitOfWork(session_factory) as uow:
        await uow.memory_items.add(item)
        await uow.commit()

    async with MemoryUnitOfWork(session_factory) as uow:
        fetched = await uow.memory_items.get_by_id(item.id)
        assert fetched is not None
        assert fetched.content == "What is a derivative?"
        assert fetched.role is TurnRole.USER

        listed = await uow.memory_items.list_for_conversation(conversation_id)
        assert len(listed) == 1

    await engine.dispose()


async def test_delete_expired_removes_only_expired_rows(
    _migrated_database: None,  # noqa: ANN001
) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    expired = MemoryItem(
        conversation_id=uuid4(),
        user_id=uuid4(),
        memory_type=MemoryType.SHORT_TERM_TURN,
        content="old",
        role=TurnRole.USER,
        sequence_number=0,
        expires_at=utc_now() - timedelta(days=1),
    )
    fresh = MemoryItem(
        conversation_id=uuid4(),
        user_id=uuid4(),
        memory_type=MemoryType.SHORT_TERM_TURN,
        content="new",
        role=TurnRole.USER,
        sequence_number=0,
        expires_at=utc_now() + timedelta(days=1),
    )
    async with MemoryUnitOfWork(session_factory) as uow:
        await uow.memory_items.add(expired)
        await uow.memory_items.add(fresh)
        await uow.commit()

    async with MemoryUnitOfWork(session_factory) as uow:
        removed = await uow.memory_items.delete_expired(before=utc_now())
        await uow.commit()
        assert removed >= 1

    async with MemoryUnitOfWork(session_factory) as uow:
        assert await uow.memory_items.get_by_id(expired.id) is None
        assert await uow.memory_items.get_by_id(fresh.id) is not None

    await engine.dispose()
