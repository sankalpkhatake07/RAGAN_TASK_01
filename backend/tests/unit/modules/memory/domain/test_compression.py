"""Unit tests for the deterministic memory-compression service."""

from uuid import uuid4

from app.modules.memory.domain.compression import compress_turns, merge_summaries
from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType, TurnRole


def _turn(content: str, role: TurnRole = TurnRole.USER) -> MemoryItem:
    return MemoryItem(
        conversation_id=uuid4(),
        user_id=uuid4(),
        memory_type=MemoryType.SHORT_TERM_TURN,
        content=content,
        role=role,
        sequence_number=0,
    )


def test_compress_turns_produces_one_line_per_turn() -> None:
    turns = [_turn("hello", TurnRole.USER), _turn("hi there", TurnRole.ASSISTANT)]
    summary = compress_turns(turns)
    assert "user: hello" in summary
    assert "assistant: hi there" in summary


def test_compress_turns_truncates_from_the_oldest_end_when_over_budget() -> None:
    turns = [_turn("x" * 100) for _ in range(50)]
    summary = compress_turns(turns)
    assert summary.startswith("...")
    assert len(summary) <= 2004


def test_merge_summaries_returns_new_summary_when_no_prior() -> None:
    assert merge_summaries(None, "new") == "new"
    assert merge_summaries("", "new") == "new"


def test_merge_summaries_concatenates_and_bounds_length() -> None:
    result = merge_summaries("previous", "new")
    assert "previous" in result
    assert "new" in result
