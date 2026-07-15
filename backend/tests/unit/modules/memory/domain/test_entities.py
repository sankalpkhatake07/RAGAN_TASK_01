"""Unit tests for `MemoryItem` domain invariants."""

from uuid import uuid4

import pytest

from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType, TurnRole


def test_memory_item_rejects_out_of_range_importance_score() -> None:
    with pytest.raises(ValueError, match="importance_score"):
        MemoryItem(
            conversation_id=uuid4(),
            user_id=uuid4(),
            memory_type=MemoryType.SHORT_TERM_TURN,
            content="x",
            role=TurnRole.USER,
            sequence_number=0,
            importance_score=1.5,
        )


def test_short_term_turn_requires_a_role() -> None:
    with pytest.raises(ValueError, match="role"):
        MemoryItem(
            conversation_id=uuid4(),
            user_id=uuid4(),
            memory_type=MemoryType.SHORT_TERM_TURN,
            content="x",
            sequence_number=0,
        )


def test_long_term_summary_does_not_require_a_role() -> None:
    item = MemoryItem(
        conversation_id=uuid4(),
        user_id=uuid4(),
        memory_type=MemoryType.LONG_TERM_SUMMARY,
        content="summary text",
        sequence_number=0,
    )
    assert item.role is None
