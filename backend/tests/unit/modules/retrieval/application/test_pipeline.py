"""Unit tests for `HybridRetrievalPipeline` against in-memory fakes."""

from uuid import uuid4

from app.core.config import Settings
from app.modules.chunking.application.dtos import (
    ChunkMetadataSummary,
    ChunkSearchResult,
    ChunkSummary,
)
from app.modules.retrieval.application.dtos import SearchFiltersRequest
from app.modules.retrieval.application.pipeline import HybridRetrievalPipeline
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


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = dict(
        database_url="postgresql+asyncpg://u:p@localhost/db",
        redis_url="redis://localhost",
        qdrant_url="http://localhost:6333",
        jwt_private_key="x",
        jwt_public_key="y",
    )
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _chunk_summary(*, content: str) -> ChunkSummary:
    return ChunkSummary(
        id=uuid4(),
        processing_job_id=uuid4(),
        parent_chunk_id=None,
        sequence_number=0,
        document_sequence=0,
        content=content,
        content_hash=content,
        estimated_tokens=len(content.split()),
        estimated_words=len(content.split()),
        estimated_characters=len(content),
        metadata=ChunkMetadataSummary(
            subject=None,
            chapter=None,
            topic=None,
            section=None,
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


def _pipeline(
    *,
    dense_matches: list[QdrantMatch],
    sparse_results: list[ChunkSearchResult],
    all_chunks: list[ChunkSummary],
    uow: FakeRetrievalUnitOfWork | None = None,
    cache: FakeRetrievalCache | None = None,
) -> tuple[HybridRetrievalPipeline, FakeRetrievalUnitOfWork, FakeEmbedQueryUseCase]:
    uow = uow or FakeRetrievalUnitOfWork()
    embed_query_use_case = FakeEmbedQueryUseCase()
    pipeline = HybridRetrievalPipeline(
        uow,
        embed_query_use_case,
        FakeQdrantSearchClient(dense_matches),
        FakeSearchChunksByKeywordUseCase(sparse_results),
        FakeGetChunksByIdsUseCase(all_chunks),
        FakeReRanker(),
        cache or FakeRetrievalCache(),
        _settings(),
    )
    return pipeline, uow, embed_query_use_case


async def test_run_fuses_dense_and_sparse_and_persists_a_log() -> None:
    chunk_a = _chunk_summary(content="chunk a content")
    chunk_b = _chunk_summary(content="chunk b content")

    dense_matches = [
        QdrantMatch(chunk_id=chunk_a.id, score=0.9, payload={}),
        QdrantMatch(chunk_id=chunk_b.id, score=0.5, payload={}),
    ]
    sparse_results = [ChunkSearchResult(chunk=chunk_b, score=2.0)]

    pipeline, uow, embed_query_use_case = _pipeline(
        dense_matches=dense_matches,
        sparse_results=sparse_results,
        all_chunks=[chunk_a, chunk_b],
    )

    result = await pipeline.run(
        actor_id=uuid4(),
        tenant_id=None,
        query_text="find chunk b",
        filters=SearchFiltersRequest(),
        top_k=10,
    )

    assert result.cache_hit is False
    assert embed_query_use_case.calls == ["find chunk b"]
    assert len(result.scored_chunks) == 2
    assert uow.committed is True
    assert len(uow.search_queries.by_id) == 1
    assert len(uow.retrieval_logs.by_id) == 1

    log = next(iter(uow.retrieval_logs.by_id.values()))
    assert log.dense_result_count == 2
    assert log.sparse_result_count == 1
    assert log.fused_result_count == 2


async def test_run_respects_top_k() -> None:
    chunks = [_chunk_summary(content=f"content {i}") for i in range(5)]
    dense_matches = [
        QdrantMatch(chunk_id=c.id, score=1.0 - i * 0.1, payload={}) for i, c in enumerate(chunks)
    ]

    pipeline, _, _ = _pipeline(dense_matches=dense_matches, sparse_results=[], all_chunks=chunks)

    result = await pipeline.run(
        actor_id=uuid4(), tenant_id=None, query_text="q", filters=SearchFiltersRequest(), top_k=2
    )

    assert len(result.scored_chunks) == 2


async def test_run_drops_results_below_similarity_threshold() -> None:
    chunk = _chunk_summary(content="barely relevant")
    dense_matches = [QdrantMatch(chunk_id=chunk.id, score=0.01, payload={})]

    uow = FakeRetrievalUnitOfWork()
    embed_query_use_case = FakeEmbedQueryUseCase()
    pipeline = HybridRetrievalPipeline(
        uow,
        embed_query_use_case,
        FakeQdrantSearchClient(dense_matches),
        FakeSearchChunksByKeywordUseCase([]),
        FakeGetChunksByIdsUseCase([chunk]),
        FakeReRanker(score_fn=lambda _: 0.0),
        FakeRetrievalCache(),
        _settings(retrieval_similarity_threshold=0.99),
    )

    result = await pipeline.run(
        actor_id=uuid4(), tenant_id=None, query_text="q", filters=SearchFiltersRequest(), top_k=10
    )

    assert result.scored_chunks == []
    assert result.confidence_score == 0.0


async def test_second_identical_search_hits_the_cache() -> None:
    chunk = _chunk_summary(content="cached content")
    dense_matches = [QdrantMatch(chunk_id=chunk.id, score=0.8, payload={})]
    cache = FakeRetrievalCache()
    uow = FakeRetrievalUnitOfWork()

    pipeline, _, embed_query_use_case = _pipeline(
        dense_matches=dense_matches,
        sparse_results=[],
        all_chunks=[chunk],
        uow=uow,
        cache=cache,
    )

    first = await pipeline.run(
        actor_id=uuid4(), tenant_id=None, query_text="q", filters=SearchFiltersRequest(), top_k=10
    )
    assert first.cache_hit is False
    assert len(embed_query_use_case.calls) == 1

    second = await pipeline.run(
        actor_id=uuid4(), tenant_id=None, query_text="q", filters=SearchFiltersRequest(), top_k=10
    )
    assert second.cache_hit is True
    # The embedding use case is never called again on a cache hit.
    assert len(embed_query_use_case.calls) == 1
    # Both searches are still logged, even on a cache hit.
    assert len(uow.search_queries.by_id) == 2
