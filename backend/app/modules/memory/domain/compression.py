"""Deterministic memory compression — the always-available floor.

No LLM call: a real, dependency-free, purely-extractive compression
strategy (concatenate the aging turns into one bounded summary), playing
the same "always-available floor" role `HashingEmbeddingProvider`
(embedding) and `LexicalOverlapReRanker` (retrieval) already play in
this codebase. LLM-based abstractive summarization via `llm_gateway` is
a documented, real future extension — not required for this milestone's
correctness, and adding it now would make memory compression depend on
provider availability for a purely internal bookkeeping operation.
"""

from app.modules.memory.domain.entities import MemoryItem
from app.modules.memory.domain.enums import MemoryType

SUMMARY_IMPORTANCE_SCORE = 0.5
"""Fixed score for compressed summaries — lower than a fresh short-term
turn's default `1.0`, reflecting that detail was already lost in
compression, but never `0.0` (a summary is still meaningful context)."""

_MAX_SUMMARY_CHARACTERS = 2000


def compress_turns(turns: list[MemoryItem]) -> str:
    """Fold a list of short-term turns (oldest-first) into one bounded
    summary string. Purely extractive: each turn becomes one
    `"{role}: {content}"` line, truncated from the *oldest* end if the
    combined text exceeds the budget — the most recent aging-out turns
    are the ones most likely to still matter to the next response."""

    lines = [f"{turn.role.value}: {turn.content}" for turn in turns if turn.role is not None]
    summary = "\n".join(lines)
    if len(summary) <= _MAX_SUMMARY_CHARACTERS:
        return summary
    return "...\n" + summary[-_MAX_SUMMARY_CHARACTERS:]


def merge_summaries(previous_summary: str | None, new_summary: str) -> str:
    """Combine an existing long-term summary with a freshly-compressed
    batch, re-applying the same truncation budget so repeated
    compressions never grow the summary unboundedly."""

    if not previous_summary:
        return new_summary
    combined = f"{previous_summary}\n{new_summary}"
    if len(combined) <= _MAX_SUMMARY_CHARACTERS:
        return combined
    return "...\n" + combined[-_MAX_SUMMARY_CHARACTERS:]


def assert_compressible(turns: list[MemoryItem]) -> None:
    if any(turn.memory_type is not MemoryType.SHORT_TERM_TURN for turn in turns):
        raise ValueError("compress_turns only accepts short_term_turn items")
