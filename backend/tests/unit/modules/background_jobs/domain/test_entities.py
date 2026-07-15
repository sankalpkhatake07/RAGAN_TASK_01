"""Unit tests for the `DeadLetterEntry` domain entity (Milestone 13)."""

from uuid import uuid4

import pytest

from app.modules.background_jobs.domain.entities import DeadLetterEntry
from app.modules.background_jobs.domain.enums import DeadLetterStatus
from app.modules.background_jobs.domain.exceptions import DeadLetterEntryAlreadyReplayedError


def _entry() -> DeadLetterEntry:
    return DeadLetterEntry(
        task_name="memory.expire_stale",
        payload={"foo": "bar"},
        error_message="boom",
        retry_count=3,
    )


def test_new_entry_defaults_to_pending() -> None:
    entry = _entry()
    assert entry.status is DeadLetterStatus.PENDING
    assert entry.replayed_at is None
    assert entry.replayed_by is None


def test_mark_replayed_sets_status_actor_and_timestamp() -> None:
    entry = _entry()
    actor_id = uuid4()

    entry.mark_replayed(actor_id=actor_id)

    assert entry.status is DeadLetterStatus.REPLAYED
    assert entry.replayed_by == actor_id
    assert entry.replayed_at is not None


def test_mark_replayed_twice_raises_already_replayed() -> None:
    entry = _entry()
    entry.mark_replayed(actor_id=uuid4())

    with pytest.raises(DeadLetterEntryAlreadyReplayedError):
        entry.mark_replayed(actor_id=uuid4())
