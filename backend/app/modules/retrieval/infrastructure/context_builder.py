"""Context assembly (design explanation §5): duplicate removal,
parent-child merge, and token-budget compression with chunk
prioritization.
"""

from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from app.modules.chunking.application.dtos import ChunkSummary
from app.modules.retrieval.domain.constants import CHARACTERS_PER_TOKEN_ESTIMATE


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    chunk: ChunkSummary
    score: float


@dataclass(frozen=True, slots=True)
class ContextBlock:
    """One or more retrieved chunks sharing a `parent_chunk_id`, merged
    into a single coherent block in reading order (`sequence_number`)."""

    content: str
    chunk_ids: list[UUID]
    score: float
    chunk_type: str | None
    chapter: str | None
    section: str | None


def deduplicate(chunks: list[ScoredChunk]) -> list[ScoredChunk]:
    """Drop chunks with a `content_hash` already seen at a higher score
    — a chunk found by both the dense and sparse legs surfaces once,
    keeping its best score."""

    seen_hashes: set[str] = set()
    deduplicated: list[ScoredChunk] = []
    for scored in sorted(chunks, key=lambda c: c.score, reverse=True):
        if scored.chunk.content_hash in seen_hashes:
            continue
        seen_hashes.add(scored.chunk.content_hash)
        deduplicated.append(scored)
    return deduplicated


def merge_parent_child(chunks: list[ScoredChunk]) -> list[ContextBlock]:
    """Group retrieved chunks that share a `parent_chunk_id` (or, for a
    chunk with no parent, group of one) into a single `ContextBlock`,
    concatenated in `sequence_number` order — coherent multi-chunk
    sections instead of disconnected fragments. Only merges chunks that
    are themselves part of the retrieved set; it does not fetch
    un-retrieved siblings."""

    groups: dict[UUID, list[ScoredChunk]] = defaultdict(list)
    for scored in chunks:
        key = scored.chunk.parent_chunk_id or scored.chunk.id
        groups[key].append(scored)

    blocks: list[ContextBlock] = []
    for members in groups.values():
        ordered = sorted(members, key=lambda m: m.chunk.sequence_number)
        anchor_metadata = ordered[0].chunk.metadata
        blocks.append(
            ContextBlock(
                content="\n\n".join(m.chunk.content for m in ordered),
                chunk_ids=[m.chunk.id for m in ordered],
                score=max(m.score for m in members),
                chunk_type=anchor_metadata.chunk_type if anchor_metadata else None,
                chapter=anchor_metadata.chapter if anchor_metadata else None,
                section=anchor_metadata.section if anchor_metadata else None,
            )
        )

    return sorted(blocks, key=lambda b: b.score, reverse=True)


def compress_to_budget(blocks: list[ContextBlock], *, token_budget: int) -> list[ContextBlock]:
    """Greedily include blocks in descending-score order (chunk
    prioritization) until `token_budget` is exhausted."""

    included: list[ContextBlock] = []
    used_tokens = 0

    for block in blocks:
        estimated_tokens = max(1, round(len(block.content) / CHARACTERS_PER_TOKEN_ESTIMATE))
        if included and used_tokens + estimated_tokens > token_budget:
            break
        included.append(block)
        used_tokens += estimated_tokens
        if used_tokens >= token_budget:
            break

    return included
