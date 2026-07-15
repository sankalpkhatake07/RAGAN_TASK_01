"""Unit tests for Memory application use cases against in-memory fakes."""

from uuid import uuid4

from app.modules.memory.application.dtos import (
    AppendConversationTurnRequest,
    GetConversationContextRequest,
)
from app.modules.memory.application.use_cases.memory_use_cases import (
    AppendConversationTurnUseCase,
    ExpireStaleMemoryUseCase,
    GetConversationContextUseCase,
)
from app.modules.memory.domain.enums import MemoryType, TurnRole
from tests.unit.modules.memory.application.fakes import (
    FakeMemoryContextCache,
    FakeMemoryUnitOfWork,
)


def _append_use_case(
    uow: FakeMemoryUnitOfWork, cache: FakeMemoryContextCache, *, max_turns: int = 4
) -> AppendConversationTurnUseCase:
    return AppendConversationTurnUseCase(
        uow, cache, max_short_term_turns=max_turns, item_ttl_days=90
    )


async def test_append_turn_persists_short_term_turn() -> None:
    uow = FakeMemoryUnitOfWork()
    cache = FakeMemoryContextCache()
    conversation_id = uuid4()
    user_id = uuid4()

    result = await _append_use_case(uow, cache).execute(
        AppendConversationTurnRequest(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=None,
            role=TurnRole.USER,
            content="What is a derivative?",
        )
    )

    assert result.memory_type is MemoryType.SHORT_TERM_TURN
    assert result.sequence_number == 0
    assert conversation_id in cache.invalidated


async def test_append_turn_beyond_window_triggers_compression() -> None:
    uow = FakeMemoryUnitOfWork()
    cache = FakeMemoryContextCache()
    conversation_id = uuid4()
    user_id = uuid4()
    use_case = _append_use_case(uow, cache, max_turns=3)

    for i in range(5):
        await use_case.execute(
            AppendConversationTurnRequest(
                conversation_id=conversation_id,
                user_id=user_id,
                tenant_id=None,
                role=TurnRole.USER if i % 2 == 0 else TurnRole.ASSISTANT,
                content=f"turn {i}",
            )
        )

    remaining_turns = await uow.memory_items.list_for_conversation(
        conversation_id, memory_type=MemoryType.SHORT_TERM_TURN
    )
    summaries = await uow.memory_items.list_for_conversation(
        conversation_id, memory_type=MemoryType.LONG_TERM_SUMMARY
    )
    assert len(remaining_turns) == 3
    assert len(summaries) == 1
    assert "turn 0" in summaries[0].content
    assert "turn 1" in summaries[0].content


async def test_second_compression_merges_with_prior_summary() -> None:
    uow = FakeMemoryUnitOfWork()
    cache = FakeMemoryContextCache()
    conversation_id = uuid4()
    user_id = uuid4()
    use_case = _append_use_case(uow, cache, max_turns=2)

    for i in range(6):
        await use_case.execute(
            AppendConversationTurnRequest(
                conversation_id=conversation_id,
                user_id=user_id,
                tenant_id=None,
                role=TurnRole.USER,
                content=f"turn {i}",
            )
        )

    summaries = await uow.memory_items.list_for_conversation(
        conversation_id, memory_type=MemoryType.LONG_TERM_SUMMARY
    )
    assert len(summaries) == 1
    assert "turn 0" in summaries[0].content
    assert "turn 3" in summaries[0].content


async def test_get_conversation_context_returns_cached_value_without_hitting_repository() -> None:
    uow = FakeMemoryUnitOfWork()
    cache = FakeMemoryContextCache()
    conversation_id = uuid4()

    from app.modules.memory.application.dtos import ConversationContext

    cached = ConversationContext(
        conversation_id=conversation_id, recent_turns=[], summary="cached", estimated_tokens=1
    )
    await cache.set(cached)

    result = await GetConversationContextUseCase(uow, cache).execute(
        GetConversationContextRequest(conversation_id=conversation_id)
    )
    assert result.summary == "cached"


async def test_get_conversation_context_assembles_and_caches_on_miss() -> None:
    uow = FakeMemoryUnitOfWork()
    cache = FakeMemoryContextCache()
    conversation_id = uuid4()
    user_id = uuid4()

    await _append_use_case(uow, cache).execute(
        AppendConversationTurnRequest(
            conversation_id=conversation_id,
            user_id=user_id,
            tenant_id=None,
            role=TurnRole.USER,
            content="Hello",
        )
    )

    result = await GetConversationContextUseCase(uow, cache).execute(
        GetConversationContextRequest(conversation_id=conversation_id)
    )
    assert len(result.recent_turns) == 1
    assert result.recent_turns[0]["content"] == "Hello"
    assert conversation_id in cache.store


async def test_expire_stale_memory_removes_only_expired_items() -> None:
    from datetime import timedelta

    from app.modules.memory.domain.entities import MemoryItem
    from app.shared.utils.datetime_utils import utc_now

    uow = FakeMemoryUnitOfWork()
    expired_item = MemoryItem(
        conversation_id=uuid4(),
        user_id=uuid4(),
        memory_type=MemoryType.SHORT_TERM_TURN,
        content="old",
        role=TurnRole.USER,
        sequence_number=0,
        expires_at=utc_now() - timedelta(days=1),
    )
    fresh_item = MemoryItem(
        conversation_id=uuid4(),
        user_id=uuid4(),
        memory_type=MemoryType.SHORT_TERM_TURN,
        content="new",
        role=TurnRole.USER,
        sequence_number=0,
        expires_at=utc_now() + timedelta(days=1),
    )
    await uow.memory_items.add(expired_item)
    await uow.memory_items.add(fresh_item)

    removed = await ExpireStaleMemoryUseCase(uow).execute(None)

    assert removed == 1
    assert await uow.memory_items.get_by_id(expired_item.id) is None
    assert await uow.memory_items.get_by_id(fresh_item.id) is not None
