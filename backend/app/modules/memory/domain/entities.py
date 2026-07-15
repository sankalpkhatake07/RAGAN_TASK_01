"""Conversation Memory domain entities.

`MemoryItem` is the aggregate root — one row per memory unit (a raw
short-term turn, or a compressed long-term summary), matching the flat,
independently-queryable `memory_items` table shape `DATABASE.md`
reserved from Milestone 0 onward and never implemented until now.
There is deliberately no separate `ConversationMemory` aggregate
wrapping a list of turns: a conversation's memory is the *set* of
`MemoryItem` rows sharing its `conversation_id`, queried directly —
the same "no aggregate where the table is already the natural
consistency boundary" judgment this codebase applied to `SearchQuery`/
`RetrievalLog` (Milestone 7).
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.base_entity import AggregateRoot
from app.modules.memory.domain.enums import MemoryType, TurnRole


@dataclass(kw_only=True)
class MemoryItem(AggregateRoot):
    """A single unit of conversational memory.

    `importance_score` (0..1) is reserved for a future memory-eviction
    policy that prioritizes what to keep under storage pressure — this
    milestone always writes `1.0` for short-term turns and a fixed,
    documented score for summaries (see `compression.py`), but the field
    exists now so a future scoring model needs no schema change.
    `vector_ref` is an optional Qdrant point ID for semantic memory
    lookup — populated only if the caller opts in to embedding a memory
    item (out of scope for the default flow this milestone; see
    `AI_PLATFORM.md`/module README for the documented forward extension).
    """

    conversation_id: UUID
    user_id: UUID
    tenant_id: UUID | None = None
    memory_type: MemoryType
    content: str
    role: TurnRole | None = None
    sequence_number: int
    importance_score: float = 1.0
    vector_ref: str | None = None
    expires_at: datetime | None = None

    def __post_init__(self) -> None:
        if not (0.0 <= self.importance_score <= 1.0):
            raise ValueError("importance_score must be between 0 and 1")
        if self.memory_type is MemoryType.SHORT_TERM_TURN and self.role is None:
            raise ValueError("short_term_turn items must carry a role")
