"""The core embedding pipeline (design explanation §1/§4): fetch chunks
→ batch → cache/duplicate check → provider call → quality validation →
Qdrant upsert → Postgres metadata persistence.

Invoked by the registered `QueuePort` task handler
(`app.modules.embedding.infrastructure.task_handlers`) for one
`EmbeddingJob` at a time, never called directly from an API route.
Mirrors `ProcessOCRJobUseCase`/`ProcessChunkingJobUseCase`'s bounded-
retry-with-FAILED-as-DLQ pattern.
"""

from itertools import batched
from uuid import UUID

from app.core.logging import get_logger
from app.domain.enums import ProcessingStatus
from app.modules.chunking.application.dtos import ChunkSummary, GetProcessingJobRequest
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.embedding.domain.entities import Embedding, EmbeddingJob, EmbeddingVersion
from app.modules.embedding.domain.ports.provider import EmbeddingProviderPort
from app.modules.embedding.infrastructure.payload_builder import build_payload
from app.modules.embedding.infrastructure.qdrant_collection_manager import QdrantCollectionManager
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork
from app.modules.embedding.infrastructure.vector_quality import compute_checksum, validate_vector
from app.shared.utils.id_utils import generate_entity_id

logger = get_logger(__name__)

_READY_CHUNKING_STATUSES = {ProcessingStatus.COMPLETED.value, ProcessingStatus.DEGRADED.value}


class ProcessEmbeddingJobUseCase:
    """Not a `UseCase[RequestT, ResponseT]` — a worker-invoked pipeline,
    not an API-triggered request/response operation, same rationale as
    `ProcessOCRJobUseCase`/`ProcessChunkingJobUseCase`."""

    def __init__(
        self,
        uow: EmbeddingUnitOfWork,
        chunking_get_use_case: GetProcessingJobUseCase,
        provider: EmbeddingProviderPort,
        qdrant_manager: QdrantCollectionManager,
        *,
        batch_size: int,
    ) -> None:
        self._uow = uow
        self._chunking_get_use_case = chunking_get_use_case
        self._provider = provider
        self._qdrant_manager = qdrant_manager
        self._batch_size = batch_size

    async def execute(self, embedding_job_id: UUID) -> None:
        async with self._uow:
            job = await self._uow.jobs.get_by_id(embedding_job_id)
            if job is None or job.is_cancelled or job.status != ProcessingStatus.QUEUED:
                return
            version = await self._uow.versions.get_by_id(job.embedding_version_id)
            if version is None:
                return

        try:
            chunking_detail = await self._chunking_get_use_case.execute(
                GetProcessingJobRequest(
                    job_id=job.processing_job_id,
                    actor_id=job.created_by,
                    tenant_id=job.tenant_id,
                    can_view_any=True,
                )
            )
            if chunking_detail.job.status not in _READY_CHUNKING_STATUSES:
                raise ValueError(
                    f"Processing job {job.processing_job_id} is no longer in an "
                    f"embeddable state (status={chunking_detail.job.status!r})"
                )
            chunks = chunking_detail.chunks
            ocr_job_id = chunking_detail.job.ocr_job_id
            degraded = chunking_detail.job.status == ProcessingStatus.DEGRADED.value
        except Exception as exc:  # noqa: BLE001
            exhausted = await self._fail_job(embedding_job_id, str(exc))
            if not exhausted:
                await self.execute(embedding_job_id)
            return

        async with self._uow:
            job = await self._uow.jobs.get_by_id(embedding_job_id)
            if job is None:
                return
            job.start_processing(total_chunks=len(chunks))
            await self._uow.jobs.save(job)
            await self._uow.commit()

        await self._qdrant_manager.ensure_collection(
            version.collection_name, dimension=version.dimension
        )

        try:
            embedded_count, skipped_count = await self._process_all_batches(
                job, chunks, version, ocr_job_id=ocr_job_id
            )
        except Exception as exc:  # noqa: BLE001
            exhausted = await self._fail_job(embedding_job_id, str(exc))
            if not exhausted:
                await self.execute(embedding_job_id)
            return

        async with self._uow:
            job = await self._uow.jobs.get_by_id(embedding_job_id)
            if job is None:
                return
            job.complete(
                embedded_count=embedded_count, skipped_count=skipped_count, degraded=degraded
            )
            await self._uow.jobs.save(job)
            await self._uow.commit()

    async def _process_all_batches(
        self,
        job: EmbeddingJob,
        chunks: list[ChunkSummary],
        version: EmbeddingVersion,
        *,
        ocr_job_id: UUID,
    ) -> tuple[int, int]:
        embedded_count = 0
        skipped_count = 0

        for batch in batched(chunks, self._batch_size):
            batch_embedded = await self._process_batch(
                list(batch), job, version, ocr_job_id=ocr_job_id
            )
            embedded_count += batch_embedded
            skipped_count += len(batch) - batch_embedded

            async with self._uow:
                current = await self._uow.jobs.get_by_id(job.id)
                if current is not None:
                    current.record_progress(
                        embedded_count=embedded_count, skipped_count=skipped_count
                    )
                    await self._uow.jobs.save(current)
                await self._uow.commit()

        return embedded_count, skipped_count

    async def _process_batch(
        self,
        batch: list[ChunkSummary],
        job: EmbeddingJob,
        version: EmbeddingVersion,
        *,
        ocr_job_id: UUID,
    ) -> int:
        pending: list[ChunkSummary] = []
        reused_vectors: dict[UUID, list[float]] = {}

        async with self._uow:
            for chunk in batch:
                already_embedded = await self._uow.embeddings.get_by_chunk_and_version(
                    chunk.id, embedding_version_id=version.id
                )
                if already_embedded is not None:
                    continue

                duplicate = await self._uow.embeddings.get_by_content_hash_and_version(
                    chunk.content_hash, embedding_version_id=version.id
                )
                if duplicate is not None:
                    vector = await self._qdrant_manager.get_vector(
                        version.collection_name, duplicate.qdrant_point_id
                    )
                    if vector is not None:
                        reused_vectors[chunk.id] = vector
                        continue

                pending.append(chunk)

        if not pending and not reused_vectors:
            return 0

        fresh_vectors: dict[UUID, list[float]] = {}
        if pending:
            # Dedup by content_hash *within this batch* too — two chunks
            # with identical content in the same batch must not pay for
            # two provider calls just because neither has a persisted
            # `Embedding` row yet for the other's duplicate-lookup to find.
            unique_by_hash: dict[str, ChunkSummary] = {}
            for chunk in pending:
                unique_by_hash.setdefault(chunk.content_hash, chunk)
            unique_chunks = list(unique_by_hash.values())

            texts = [chunk.content for chunk in unique_chunks]
            vectors = await self._provider.embed(texts)
            vector_by_hash = dict(
                zip((c.content_hash for c in unique_chunks), vectors, strict=True)
            )
            fresh_vectors = {chunk.id: vector_by_hash[chunk.content_hash] for chunk in pending}

        all_vectors = {**reused_vectors, **fresh_vectors}
        chunks_by_id = {chunk.id: chunk for chunk in batch}

        point_ids: list[UUID] = []
        vector_list: list[list[float]] = []
        payloads: list[dict[str, object]] = []
        embedding_entities: list[Embedding] = []

        for chunk_id, vector in all_vectors.items():
            norm = validate_vector(vector, expected_dimension=version.dimension)
            chunk = chunks_by_id[chunk_id]
            point_id = generate_entity_id()
            payload = build_payload(chunk, ocr_job_id=ocr_job_id, tenant_id=job.tenant_id)
            point_ids.append(point_id)
            vector_list.append(vector)
            payloads.append(payload)
            embedding_entities.append(
                Embedding(
                    tenant_id=job.tenant_id,
                    chunk_id=chunk.id,
                    embedding_job_id=job.id,
                    embedding_version_id=version.id,
                    qdrant_point_id=point_id,
                    content_hash=chunk.content_hash,
                    vector_checksum=compute_checksum(vector),
                    vector_dimension=len(vector),
                    vector_norm=norm,
                )
            )

        if point_ids:
            await self._qdrant_manager.batch_upsert(
                version.collection_name,
                point_ids=point_ids,
                vectors=vector_list,
                payloads=payloads,
            )
            async with self._uow:
                await self._uow.embeddings.add_many(embedding_entities)
                await self._uow.commit()

        return len(all_vectors)

    async def _fail_job(self, embedding_job_id: UUID, error_message: str) -> bool:
        async with self._uow:
            job = await self._uow.jobs.get_by_id(embedding_job_id)
            if job is None:
                return True
            exhausted = job.record_failure(error_message)
            await self._uow.jobs.save(job)
            await self._uow.commit()

        logger.warning(
            "embedding_job_processing_failed",
            job_id=str(embedding_job_id),
            error=error_message,
            retries_exhausted=exhausted,
        )
        return exhausted
