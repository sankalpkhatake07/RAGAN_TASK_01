"""End-to-end hybrid retrieval against the real HTTP API, a real
Postgres (every migration applied), and a real Qdrant (testcontainers) —
no mocks (CODING_STANDARDS.md §8).

Chunks are seeded directly into Postgres (bypassing OCR, which produces
zero regions in this sandbox — see `test_embedding_pipeline.py`'s
identical rationale) and embedded via the real HTTP embedding API before
each retrieval test, so search genuinely exercises dense (Qdrant),
sparse (Postgres full-text), fusion, re-ranking, and context assembly
end-to-end.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ProcessingJob
from app.modules.chunking.domain.enums import ChunkType
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def _seed_embedded_chunks(app_client, headers, user_id) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with ChunkingUnitOfWork(session_factory) as uow:
        job = ProcessingJob(ocr_job_id=uuid4(), created_by=user_id)
        job.start_processing()
        job.complete(chunks_created=2, degraded=False)
        await uow.jobs.add(job)

        chunks = [
            Chunk(
                processing_job_id=job.id,
                sequence_number=0,
                document_sequence=0,
                content="Photosynthesis is the process plants use to convert sunlight into energy.",
                content_hash=f"photo-{uuid4()}",
                estimated_tokens=10,
                estimated_words=10,
                estimated_characters=70,
            ),
            Chunk(
                processing_job_id=job.id,
                sequence_number=1,
                document_sequence=1,
                content="The mitochondria is the powerhouse of the cell.",
                content_hash=f"mito-{uuid4()}",
                estimated_tokens=8,
                estimated_words=8,
                estimated_characters=48,
            ),
        ]
        saved_chunks = await uow.chunks.add_many(chunks)
        await uow.chunk_metadata.add_many(
            [
                ChunkMetadata(chunk_id=c.id, chunk_type=ChunkType.PARAGRAPH, subject="Biology")
                for c in saved_chunks
            ]
        )
        await uow.commit()

    await engine.dispose()

    embed_response = await app_client.post(
        "/api/v1/embeddings/jobs", json={"processing_job_id": str(job.id)}, headers=headers
    )
    assert embed_response.status_code == 202
    embedding_job_id = embed_response.json()["data"]["id"]

    detail = await app_client.get(f"/api/v1/embeddings/jobs/{embedding_job_id}", headers=headers)
    assert detail.json()["data"]["status"] == "completed"
    assert detail.json()["data"]["embedded_count"] == 2


async def test_search_finds_relevant_chunks(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "retrieval-search@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]

    await _seed_embedded_chunks(app_client, headers, user_id)

    response = await app_client.post(
        "/api/v1/retrieval/search",
        json={"query_text": "photosynthesis sunlight energy", "top_k": 5},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["results"]) >= 1
    assert any("Photosynthesis" in r["content"] for r in data["results"])
    assert data["confidence_score"] > 0.0


async def test_search_applies_subject_filter(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "retrieval-filter@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]

    await _seed_embedded_chunks(app_client, headers, user_id)

    response = await app_client.post(
        "/api/v1/retrieval/search",
        json={
            "query_text": "cell biology",
            "top_k": 5,
            "filters": {"subject": "Nonexistent Subject"},
        },
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["results"] == []


async def test_retrieve_context_assembles_blocks(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "retrieval-context@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]

    await _seed_embedded_chunks(app_client, headers, user_id)

    response = await app_client.post(
        "/api/v1/retrieval/context",
        json={"query_text": "mitochondria powerhouse", "top_k": 5, "token_budget": 500},
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["blocks"]) >= 1
    assert data["total_estimated_tokens"] > 0


async def test_debug_retrieval_exposes_pipeline_internals(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "retrieval-debug@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]

    await _seed_embedded_chunks(app_client, headers, user_id)

    search_response = await app_client.post(
        "/api/v1/retrieval/search",
        json={"query_text": "photosynthesis", "top_k": 5},
        headers=headers,
    )
    search_query_id = search_response.json()["data"]["search_query_id"]

    debug_response = await app_client.get(
        f"/api/v1/retrieval/debug/{search_query_id}", headers=headers
    )
    assert debug_response.status_code == 200
    debug_data = debug_response.json()["data"]
    assert debug_data["query_text"] == "photosynthesis"
    assert debug_data["dense_result_count"] >= 0


async def test_debug_retrieval_owned_by_another_user_returns_not_found(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    owner_headers = await _register_and_login(app_client, "retrieval-debug-owner@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=owner_headers)
    user_id = me.json()["data"]["id"]
    await _seed_embedded_chunks(app_client, owner_headers, user_id)

    search_response = await app_client.post(
        "/api/v1/retrieval/search", json={"query_text": "photosynthesis"}, headers=owner_headers
    )
    search_query_id = search_response.json()["data"]["search_query_id"]

    attacker_headers = await _register_and_login(app_client, "retrieval-debug-attacker@example.com")
    response = await app_client.get(
        f"/api/v1/retrieval/debug/{search_query_id}", headers=attacker_headers
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SEARCH_QUERY_NOT_FOUND"


async def test_search_statistics_reflects_recent_searches(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "retrieval-stats@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]
    await _seed_embedded_chunks(app_client, headers, user_id)

    await app_client.post(
        "/api/v1/retrieval/search", json={"query_text": "photosynthesis"}, headers=headers
    )

    response = await app_client.get("/api/v1/retrieval/stats", headers=headers)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_searches"] >= 1
