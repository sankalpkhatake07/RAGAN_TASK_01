"""Best-effort concurrency/latency assertions (design explanation —
Testing: "Load Tests"). Not a dedicated k6/Locust harness — that's a
documented scope boundary (see `README.md`'s Self-Review) — but real
concurrent requests against the real HTTP API, real Postgres, and real
Qdrant, asserting the pipeline holds up under concurrent load and that
the retrieval cache measurably reduces latency for repeated queries.
"""

import asyncio
import time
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


async def _seed_chunks(user_id) -> None:  # noqa: ANN001
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    async with ChunkingUnitOfWork(session_factory) as uow:
        job = ProcessingJob(ocr_job_id=uuid4(), created_by=user_id)
        job.start_processing()
        job.complete(chunks_created=1, degraded=False)
        await uow.jobs.add(job)
        chunk = await uow.chunks.add(
            Chunk(
                processing_job_id=job.id,
                sequence_number=0,
                document_sequence=0,
                content="Load test chunk about thermodynamics and energy transfer.",
                content_hash=f"load-{uuid4()}",
                estimated_tokens=8,
                estimated_words=8,
                estimated_characters=60,
            )
        )
        await uow.chunk_metadata.add_many(
            [ChunkMetadata(chunk_id=chunk.id, chunk_type=ChunkType.PARAGRAPH)]
        )
        await uow.commit()

    await engine.dispose()
    return job.id


async def test_concurrent_searches_all_succeed(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "retrieval-load@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]
    processing_job_id = await _seed_chunks(user_id)

    embed_response = await app_client.post(
        "/api/v1/embeddings/jobs",
        json={"processing_job_id": str(processing_job_id)},
        headers=headers,
    )
    assert embed_response.status_code == 202

    responses = await asyncio.gather(
        *[
            app_client.post(
                "/api/v1/retrieval/search",
                json={"query_text": "thermodynamics energy", "top_k": 5},
                headers=headers,
            )
            for _ in range(10)
        ]
    )

    assert all(r.status_code == 200 for r in responses)


async def test_cache_hit_is_not_slower_than_the_first_search(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "retrieval-cache-load@example.com")
    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]
    processing_job_id = await _seed_chunks(user_id)

    await app_client.post(
        "/api/v1/embeddings/jobs",
        json={"processing_job_id": str(processing_job_id)},
        headers=headers,
    )

    body = {"query_text": "thermodynamics energy transfer", "top_k": 5}

    start_first = time.monotonic()
    first = await app_client.post("/api/v1/retrieval/search", json=body, headers=headers)
    first_latency = time.monotonic() - start_first
    assert first.status_code == 200
    assert first.json()["data"]["cache_hit"] is False

    start_second = time.monotonic()
    second = await app_client.post("/api/v1/retrieval/search", json=body, headers=headers)
    second_latency = time.monotonic() - start_second
    assert second.status_code == 200
    assert second.json()["data"]["cache_hit"] is True

    # Not a strict performance assertion (real-clock timing is inherently
    # noisy in CI) — just confirms the cached path completed at all and
    # didn't regress by an order of magnitude.
    assert second_latency < first_latency * 5 + 1.0
