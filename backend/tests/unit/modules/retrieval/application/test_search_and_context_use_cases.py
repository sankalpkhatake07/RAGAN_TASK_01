"""Unit tests for `SearchUseCase` and `RetrieveContextUseCase` — thin
wrappers over `HybridRetrievalPipeline`, verified here for correct
response shaping (raw results vs. assembled context)."""

from uuid import uuid4

from app.core.config import Settings
from app.modules.chunking.application.dtos import ChunkMetadataSummary, ChunkSummary
from app.modules.retrieval.application.dtos import (
    RetrieveContextRequest,
    SearchFiltersRequest,
    SearchRequest,
)
from app.modules.retrieval.application.pipeline import HybridRetrievalPipeline
from app.modules.retrieval.application.use_cases.retrieve_context_use_case import (
    RetrieveContextUseCase,
)
from app.modules.retrieval.application.use_cases.search_use_case import SearchUseCase
from app.modules.retrieval.infrastructure.qdrant_search_client import QdrantMatch
from app.shared.utils.datetime_utils import utc_now
from tests.unit.modules.retrieval.application.fakes import (
    FakeEmbedQueryUseCase,
    FakeGetChunksByIdsUseCase,
    FakeQdrantSearchClient,
    FakeReRanker,
    FakeRetrievalCache,
    FakeRetrievalUnitOfWork,
    FakeSearchChunksByKeywordUseCase,
)


def _settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost",
        qdrant_url="http://localhost:6333",
        jwt_private_key="x",
        jwt_public_key="y",
    )


def _chunk_summary(*, content: str, parent_chunk_id: object | None = None) -> ChunkSummary:
    return ChunkSummary(
        id=uuid4(),
        processing_job_id=uuid4(),
        parent_chunk_id=parent_chunk_id,  # type: ignore[arg-type]
        sequence_number=0,
        document_sequence=0,
        content=content,
        content_hash=content,
        estimated_tokens=len(content.split()),
        estimated_words=len(content.split()),
        estimated_characters=len(content),
        metadata=ChunkMetadataSummary(
            subject="Math",
            chapter="Ch1",
            topic=None,
            section="1.1",
            heading_level=None,
            page_start=None,
            page_end=None,
            chunk_type="paragraph",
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
        ),
    )


def _pipeline(chunk: ChunkSummary) -> HybridRetrievalPipeline:
    dense_matches = [QdrantMatch(chunk_id=chunk.id, score=0.9, payload={})]
    return HybridRetrievalPipeline(
        FakeRetrievalUnitOfWork(),
        FakeEmbedQueryUseCase(),
        FakeQdrantSearchClient(dense_matches),
        FakeSearchChunksByKeywordUseCase([]),
        FakeGetChunksByIdsUseCase([chunk]),
        FakeReRanker(),
        FakeRetrievalCache(),
        _settings(),
    )


async def test_search_use_case_returns_raw_ranked_results() -> None:
    chunk = _chunk_summary(content="a searchable chunk")
    use_case = SearchUseCase(_pipeline(chunk))

    result = await use_case.execute(
        SearchRequest(
            actor_id=uuid4(),
            tenant_id=None,
            query_text="searchable",
            filters=SearchFiltersRequest(),
        )
    )

    assert len(result.results) == 1
    assert result.results[0].chunk_id == chunk.id
    assert result.results[0].chapter == "Ch1"


async def test_retrieve_context_use_case_assembles_blocks() -> None:
    chunk = _chunk_summary(content="a chunk to assemble")
    use_case = RetrieveContextUseCase(_pipeline(chunk))

    result = await use_case.execute(
        RetrieveContextRequest(
            actor_id=uuid4(), tenant_id=None, query_text="assemble", filters=SearchFiltersRequest()
        )
    )

    assert len(result.blocks) == 1
    assert result.blocks[0].content == "a chunk to assemble"
    assert result.total_estimated_tokens > 0
