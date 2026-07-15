"""Timezone-aware datetime helpers.

Centralized so "now" is always UTC and timezone-aware everywhere in the
codebase — a naive `datetime.utcnow()` scattered through business logic is
a recurring source of subtle bugs when compared against timezone-aware
database timestamps (`timestamptz`, DATABASE.md §2).
"""

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""

    return datetime.now(UTC)
