"""Enums for the Conversation Memory module (`AI_PLATFORM.md`-adjacent —
memory is a distinct concern from prompt/model registries, but shares
this codebase's "no bare strings for a closed state set" discipline).
"""

from enum import Enum


class MemoryType(str, Enum):
    """What kind of memory a `MemoryItem` row represents.

    `SHORT_TERM_TURN` rows are raw, individual Q&A turns kept verbatim
    for a bounded recent window. `LONG_TERM_SUMMARY` rows are the
    compressed result of aging short-term turns out of that window —
    never both at once for the same row.
    """

    SHORT_TERM_TURN = "short_term_turn"
    LONG_TERM_SUMMARY = "long_term_summary"


class TurnRole(str, Enum):
    """Which side of the conversation produced a short-term turn."""

    USER = "user"
    ASSISTANT = "assistant"
