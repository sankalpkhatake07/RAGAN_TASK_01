"""Application-layer request/response DTOs for the Memory module."""

from dataclasses import dataclass
from uuid import UUID

from app.modules.memory.domain.enums import TurnRole


@dataclass(frozen=True, slots=True)
class AppendConversationTurnRequest:
    conversation_id: UUID
    user_id: UUID
    tenant_id: UUID | None
    role: TurnRole
    content: str


@dataclass(frozen=True, slots=True)
class TurnSummary:
    role: TurnRole
    content: str
    sequence_number: int


@dataclass(frozen=True, slots=True)
class ConversationContext:
    """The assembled short-term + long-term memory a caller (answer
    generation's prompt assembly) actually needs — never the raw
    `MemoryItem` rows, which are an internal storage detail."""

    conversation_id: UUID
    recent_turns: list[dict[str, object]]
    summary: str
    estimated_tokens: int


@dataclass(frozen=True, slots=True)
class GetConversationContextRequest:
    conversation_id: UUID
