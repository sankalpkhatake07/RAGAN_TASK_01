"""Full-pipeline integration test: real chunks seeded directly into
Postgres (bypassing OCR, which produces zero regions in this sandbox),
embedded via the real HTTP API against a real Postgres and a real Qdrant
(testcontainers) — proving genuine vector generation and genuine Qdrant
point/collection creation, not just the "zero chunks" degraded path
`test_embedding_api.py` otherwise exercises exclusively.
"""

from uuid import uuid4

from app.core.config import get_settings
from app.infrastructure.db.session import create_engine, create_session_factory
from app.infrastructure.vectorstore.qdrant_client import create_qdrant_client
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ProcessingJob
from app.modules.chunking.domain.enums import ChunkType
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.embedding.domain.constants import QDRANT_COLLECTION_PREFIX


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


async def test_real_chunks_are_embedded_and_upserted_into_a_real_qdrant_collection(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "embedding-pipeline@example.com")

    me = await app_client.get("/api/v1/auth/me", headers=headers)
    user_id = me.json()["data"]["id"]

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
                sequence_number=index,
                document_sequence=index,
                content=f"Real chunk content number {index}.",
                content_hash=f"real-hash-{index}-{uuid4()}",
                estimated_tokens=5,
                estimated_words=4,
                estimated_characters=30,
            )
            for index in range(2)
        ]
        saved_chunks = await uow.chunks.add_many(chunks)
        await uow.chunk_metadata.add_many(
            [ChunkMetadata(chunk_id=c.id, chunk_type=ChunkType.PARAGRAPH) for c in saved_chunks]
        )
        await uow.commit()

    await engine.dispose()

    submit_response = await app_client.post(
        "/api/v1/embeddings/jobs", json={"processing_job_id": str(job.id)}, headers=headers
    )
    assert submit_response.status_code == 202
    embedding_job_id = submit_response.json()["data"]["id"]

    get_response = await app_client.get(
        f"/api/v1/embeddings/jobs/{embedding_job_id}", headers=headers
    )
    detail = get_response.json()["data"]
    assert detail["status"] == "completed"
    assert detail["embedded_count"] == 2
    assert detail["skipped_count"] == 0

    embedding_version_id = detail["embedding_version_id"]
    collection_name = f"{QDRANT_COLLECTION_PREFIX}{embedding_version_id}"

    qdrant_client = create_qdrant_client(settings)
    assert await qdrant_client.collection_exists(collection_name)
    info = await qdrant_client.get_collection(collection_name)
    assert info.points_count == 2
    await qdrant_client.close()

    stats_response = await app_client.get(
        "/api/v1/embeddings/collections/stats",
        params={"embedding_version_id": embedding_version_id},
        headers=headers,
    )
    stats = stats_response.json()["data"]
    assert stats["points_count"] == 2
