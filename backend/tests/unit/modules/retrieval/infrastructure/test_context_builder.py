"""Unit tests for context assembly: duplicate removal, parent-child
merge, and token-budget compression."""

from uuid import uuid4

from app.modules.chunking.application.dtos import ChunkMetadataSummary, ChunkSummary
from app.modules.retrieval.infrastructure.context_builder import (
    ScoredChunk,
    compress_to_budget,
    deduplicate,
    merge_parent_child,
)
from app.shared.utils.datetime_utils import utc_now


def _metadata(*, chunk_type: str = "paragraph", chapter: str | None = None) -> ChunkMetadataSummary:
    return ChunkMetadataSummary(
        subject=None,
        chapter=chapter,
        topic=None,
        section=None,
        heading_level=None,
        page_start=None,
        page_end=None,
        chunk_type=chunk_type,
        language=None,
        difficulty=None,
        curriculum=None,
        board=None,
        grade=None,
        source="ocr",
        version=1,
        processing_version=1,
        source_engine=None,
        processing_timestamp=utc_now(),
    )


def _chunk(
    *,
    content: str,
    content_hash: str,
    sequence_number: int = 0,
    parent_chunk_id: object | None = None,
    chapter: str | None = None,
) -> ChunkSummary:
    return ChunkSummary(
        id=uuid4(),
        processing_job_id=uuid4(),
        parent_chunk_id=parent_chunk_id,  # type: ignore[arg-type]
        sequence_number=sequence_number,
        document_sequence=sequence_number,
        content=content,
        content_hash=content_hash,
        estimated_tokens=len(content.split()),
        estimated_words=len(content.split()),
        estimated_characters=len(content),
        metadata=_metadata(chapter=chapter),
    )


def test_deduplicate_keeps_highest_scoring_copy_of_a_repeated_hash() -> None:
    chunk = _chunk(content="same content", content_hash="h1")
    low = ScoredChunk(chunk=chunk, score=0.2)
    high = ScoredChunk(chunk=chunk, score=0.9)

    result = deduplicate([low, high])

    assert len(result) == 1
    assert result[0].score == 0.9


def test_deduplicate_keeps_distinct_hashes() -> None:
    a = ScoredChunk(chunk=_chunk(content="a", content_hash="h1"), score=0.5)
    b = ScoredChunk(chunk=_chunk(content="b", content_hash="h2"), score=0.5)
    assert len(deduplicate([a, b])) == 2


def test_merge_parent_child_groups_shared_parent_in_sequence_order() -> None:
    parent_id = uuid4()
    child_a = _chunk(
        content="second", content_hash="h1", sequence_number=1, parent_chunk_id=parent_id
    )
    child_b = _chunk(
        content="first", content_hash="h2", sequence_number=0, parent_chunk_id=parent_id
    )

    blocks = merge_parent_child(
        [ScoredChunk(chunk=child_a, score=0.4), ScoredChunk(chunk=child_b, score=0.9)]
    )

    assert len(blocks) == 1
    assert blocks[0].content == "first\n\nsecond"
    assert blocks[0].score == 0.9  # max of the group


def test_merge_parent_child_keeps_unrelated_chunks_separate() -> None:
    a = ScoredChunk(chunk=_chunk(content="a", content_hash="h1"), score=0.9)
    b = ScoredChunk(chunk=_chunk(content="b", content_hash="h2"), score=0.1)

    blocks = merge_parent_child([a, b])

    assert len(blocks) == 2
    assert blocks[0].score == 0.9
    assert blocks[1].score == 0.1


def test_compress_to_budget_stops_once_budget_exhausted() -> None:
    blocks = merge_parent_child(
        [
            ScoredChunk(chunk=_chunk(content="x" * 400, content_hash="h1"), score=0.9),
            ScoredChunk(chunk=_chunk(content="y" * 400, content_hash="h2"), score=0.5),
        ]
    )

    compressed = compress_to_budget(blocks, token_budget=50)

    assert len(compressed) == 1
    assert compressed[0].score == 0.9


def test_compress_to_budget_always_includes_at_least_one_block() -> None:
    blocks = merge_parent_child(
        [ScoredChunk(chunk=_chunk(content="x" * 10_000, content_hash="h1"), score=0.9)]
    )

    compressed = compress_to_budget(blocks, token_budget=1)

    assert len(compressed) == 1
