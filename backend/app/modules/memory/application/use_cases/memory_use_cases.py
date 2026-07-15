"""Memory use cases: append a turn (with bounded-window compression),
read assembled context (cache-first), and expire stale items.
"""

from datetime import datetime, timedelta
from uuid import UUID

from app.application.use_case import UseCase
from app.modules.memory.application.dtos import (
    AppendConversationTurnRequest,
    ConversationContext,
    GetConversationContextRequest,
)
from app.modules.memory.domain.compression import compress_turns, merge_summaries
from app.modules.memory.domain.constants import CHARACTERS_PER_TOKEN_ESTIMATE
from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType
from app.modules.memory.infrastructure.memory_cache import MemoryContextCache
from app.modules.memory.infrastructure.unit_of_work import MemoryUnitOfWork
from app.shared.utils.datetime_utils import utc_now


class AppendConversationTurnUseCase(UseCase[AppendConversationTurnRequest, MemoryItem]):
    """Appends one short-term turn; if the conversation's short-term
    window now exceeds `max_short_term_turns`, folds the oldest turns
    (and any prior summary) into one refreshed long-term summary item,
    keeping short-term storage bounded regardless of conversation length.
    """

    def __init__(
        self,
        uow: MemoryUnitOfWork,
        cache: MemoryContextCache,
        *,
        max_short_term_turns: int,
        item_ttl_days: int,
    ) -> None:
        self._uow = uow
        self._cache = cache
        self._max_short_term_turns = max_short_term_turns
        self._item_ttl_days = item_ttl_days

    async def execute(self, request: AppendConversationTurnRequest) -> MemoryItem:
        async with self._uow:
            existing_turns = await self._uow.memory_items.list_for_conversation(
                request.conversation_id, memory_type=MemoryType.SHORT_TERM_TURN
            )
            next_sequence = max((t.sequence_number for t in existing_turns), default=-1) + 1
            expires_at = utc_now() + timedelta(days=self._item_ttl_days)

            new_turn = MemoryItem(
                conversation_id=request.conversation_id,
                user_id=request.user_id,
                tenant_id=request.tenant_id,
                memory_type=MemoryType.SHORT_TERM_TURN,
                content=request.content,
                role=request.role,
                sequence_number=next_sequence,
                expires_at=expires_at,
            )
            await self._uow.memory_items.add(new_turn)

            all_turns = [*existing_turns, new_turn]
            if len(all_turns) > self._max_short_term_turns:
                overflow = len(all_turns) - self._max_short_term_turns
                to_compress = all_turns[:overflow]
                await self._compress(
                    request.conversation_id, request.user_id, to_compress, expires_at
                )

        await self._cache.invalidate(request.conversation_id)
        return new_turn

    async def _compress(
        self,
        conversation_id: UUID,
        user_id: UUID,
        to_compress: list[MemoryItem],
        expires_at: datetime,
    ) -> None:
        existing_summaries = await self._uow.memory_items.list_for_conversation(
            conversation_id, memory_type=MemoryType.LONG_TERM_SUMMARY
        )
        previous_summary = "\n".join(item.content for item in existing_summaries) or None
        new_summary_text = compress_turns(to_compress)
        merged = merge_summaries(previous_summary, new_summary_text)

        ids_to_remove = [item.id for item in to_compress] + [item.id for item in existing_summaries]
        await self._uow.memory_items.delete_many(ids_to_remove)

        next_sequence = max((item.sequence_number for item in to_compress), default=0)
        summary_item = MemoryItem(
            conversation_id=conversation_id,
            user_id=user_id,
            memory_type=MemoryType.LONG_TERM_SUMMARY,
            content=merged,
            sequence_number=next_sequence,
            importance_score=0.5,
            expires_at=expires_at,
        )
        await self._uow.memory_items.add(summary_item)


class GetConversationContextUseCase(UseCase[GetConversationContextRequest, ConversationContext]):
    """Cache-first assembly of a conversation's usable memory context."""

    def __init__(self, uow: MemoryUnitOfWork, cache: MemoryContextCache) -> None:
        self._uow = uow
        self._cache = cache

    async def execute(self, request: GetConversationContextRequest) -> ConversationContext:
        cached = await self._cache.get(request.conversation_id)
        if cached is not None:
            return cached

        async with self._uow:
            turns = await self._uow.memory_items.list_for_conversation(
                request.conversation_id, memory_type=MemoryType.SHORT_TERM_TURN
            )
            summaries = await self._uow.memory_items.list_for_conversation(
                request.conversation_id, memory_type=MemoryType.LONG_TERM_SUMMARY
            )

        summary_text = "\n".join(item.content for item in summaries)
        recent_turns: list[dict[str, object]] = [
            {"role": turn.role.value if turn.role else "", "content": turn.content}
            for turn in turns
        ]
        total_characters = len(summary_text) + sum(len(t.content) for t in turns)
        estimated_tokens = max(1, round(total_characters / CHARACTERS_PER_TOKEN_ESTIMATE))

        context = ConversationContext(
            conversation_id=request.conversation_id,
            recent_turns=recent_turns,
            summary=summary_text,
            estimated_tokens=estimated_tokens,
        )
        await self._cache.set(context)
        return context


class ExpireStaleMemoryUseCase(UseCase[None, int]):
    """Deletes every `MemoryItem` past its `expires_at` — a maintenance
    sweep, callable on demand and, as of Milestone 13, also dispatched
    hourly by Celery Beat via `register_memory_task_handlers`
    (`app.infrastructure.queue.celery_app`'s `beat_schedule`)."""

    def __init__(self, uow: MemoryUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: None = None) -> int:
        async with self._uow:
            return await self._uow.memory_items.delete_expired(before=utc_now())
