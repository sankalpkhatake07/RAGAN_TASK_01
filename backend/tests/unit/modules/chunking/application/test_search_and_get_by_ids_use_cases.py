"""Unit tests for `SearchChunksByKeywordUseCase` and
`GetChunksByIdsUseCase` — Milestone 7's published cross-module read
capabilities."""

from uuid import uuid4

from app.modules.chunking.application.dtos import SearchChunksRequest
from app.modules.chunking.application.use_cases.get_chunks_by_ids_use_case import (
    GetChunksByIdsRequest,
    GetChunksByIdsUseCase,
)
from app.modules.chunking.application.use_cases.search_use_case import SearchChunksByKeywordUseCase
from app.modules.chunking.domain.entities import Chunk
from tests.unit.modules.chunking.application.fakes import FakeChunkingUnitOfWork


def _chunk(*, content: str, processing_job_id: object | None = None) -> Chunk:
    return Chunk(
        processing_job_id=processing_job_id or uuid4(),  # type: ignore[arg-type]
        sequence_number=0,
        document_sequence=0,
        content=content,
        content_hash=content,
        estimated_tokens=1,
        estimated_words=1,
        estimated_characters=len(content),
    )


async def test_search_by_keyword_matches_content() -> None:
    uow = FakeChunkingUnitOfWork()
    matching = _chunk(content="Photosynthesis converts light to energy.")
    other = _chunk(content="The mitochondria is the powerhouse of the cell.")
    await uow.chunks.add(matching)
    await uow.chunks.add(other)

    use_case = SearchChunksByKeywordUseCase(uow)
    results = await use_case.execute(SearchChunksRequest(query_text="photosynthesis"))

    assert len(results) == 1
    assert results[0].chunk.id == matching.id


async def test_get_chunks_by_ids_returns_only_requested_ids() -> None:
    uow = FakeChunkingUnitOfWork()
    first = _chunk(content="first")
    second = _chunk(content="second")
    await uow.chunks.add(first)
    await uow.chunks.add(second)

    use_case = GetChunksByIdsUseCase(uow)
    results = await use_case.execute(GetChunksByIdsRequest(chunk_ids=[first.id]))

    assert len(results) == 1
    assert results[0].id == first.id
    assert results[0].processing_job_id == first.processing_job_id
