"""The core chunking pipeline (design explanation §1-§4): content
cleaning → structure detection → chunking-strategy dispatch → chunk
persistence.

Invoked by the registered `QueuePort` task handler
(`app.modules.chunking.infrastructure.task_handlers`) for one
`ProcessingJob` at a time, never called directly from an API route.
Mirrors `app.modules.ocr.application.use_cases.process_job_use_case.
ProcessOCRJobUseCase`'s bounded-retry-with-FAILED-as-DLQ pattern.
"""

import hashlib
from uuid import UUID

from app.core.logging import get_logger
from app.domain.enums import ProcessingStatus
from app.modules.chunking.domain.constants import (
    CHARACTERS_PER_TOKEN_ESTIMATE,
    DEFAULT_MAX_CHUNK_CHARACTERS,
    DEFAULT_OVERLAP_RATIO,
)
from app.modules.chunking.domain.entities import Chunk, ChunkMetadata, ChunkRelation
from app.modules.chunking.domain.enums import ChunkRelationType
from app.modules.chunking.infrastructure.chunkers.draft import ChunkDraft
from app.modules.chunking.infrastructure.chunkers.engine import (
    derive_parent_child_pairs,
    run_chunking_strategy,
)
from app.modules.chunking.infrastructure.detection.cleaning import clean_regions
from app.modules.chunking.infrastructure.detection.inputs import RegionInput
from app.modules.chunking.infrastructure.detection.structure import detect_structure
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.ocr.application.dtos import GetOCRJobRequest
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase

logger = get_logger(__name__)

_READY_OCR_STATUSES = {ProcessingStatus.COMPLETED.value, ProcessingStatus.DEGRADED.value}


class ProcessChunkingJobUseCase:
    """Not a `UseCase[RequestT, ResponseT]` — a worker-invoked pipeline,
    not an API-triggered request/response operation, same rationale as
    `ProcessOCRJobUseCase`."""

    def __init__(
        self,
        uow: ChunkingUnitOfWork,
        ocr_get_use_case: GetOCRJobUseCase,
        *,
        max_chunk_characters: int = DEFAULT_MAX_CHUNK_CHARACTERS,
        overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
    ) -> None:
        self._uow = uow
        self._ocr_get_use_case = ocr_get_use_case
        self._max_chunk_characters = max_chunk_characters
        self._overlap_ratio = overlap_ratio

    async def execute(self, processing_job_id: UUID) -> None:
        async with self._uow:
            job = await self._uow.jobs.get_by_id(processing_job_id)
            if job is None or job.is_cancelled or job.status != ProcessingStatus.QUEUED:
                return
            job.start_processing()
            await self._uow.jobs.save(job)
            await self._uow.commit()

        try:
            # Replays `job.created_by` as the actor for OCR's ownership
            # check (`GetOCRJobUseCase`) — the same user who submitted
            # the chunking job is the one who submitted (or owns) the
            # source OCR job, so this satisfies OCR's existing
            # authorization semantics rather than needing a bypass.
            ocr_detail = await self._ocr_get_use_case.execute(
                GetOCRJobRequest(
                    job_id=job.ocr_job_id,
                    actor_id=job.created_by,
                    tenant_id=job.tenant_id,
                    can_view_any=True,
                )
            )
            if ocr_detail.job.status not in _READY_OCR_STATUSES:
                raise ValueError(
                    f"OCR job {job.ocr_job_id} is no longer in a chunkable state "
                    f"(status={ocr_detail.job.status!r})"
                )

            regions = [
                RegionInput(
                    page_number=region.page_number,
                    region_type=region.region_type,
                    text=region.text or "",
                    reading_order=region.reading_order,
                    engine_used=region.engine_used,
                )
                for region in ocr_detail.regions
            ]
            structured = detect_structure(clean_regions(regions))

            drafts = [
                draft
                for draft in run_chunking_strategy(
                    job.chunking_strategy,
                    structured,
                    max_characters=self._max_chunk_characters,
                    overlap_ratio=self._overlap_ratio,
                )
                if draft.content
            ]
            degraded = ocr_detail.job.status == ProcessingStatus.DEGRADED.value
        except Exception as exc:  # noqa: BLE001
            exhausted = await self._fail_job(processing_job_id, str(exc))
            if not exhausted:
                await self.execute(processing_job_id)
            return

        await self._persist_chunks(processing_job_id, drafts, degraded=degraded)

    async def _persist_chunks(
        self, processing_job_id: UUID, drafts: list[ChunkDraft], *, degraded: bool
    ) -> None:
        async with self._uow:
            job = await self._uow.jobs.get_by_id(processing_job_id)
            if job is None:
                return

            chunks = [
                Chunk(
                    processing_job_id=processing_job_id,
                    sequence_number=index,
                    document_sequence=index,
                    content=draft.content,
                    content_hash=hashlib.sha256(draft.content.encode()).hexdigest(),
                    estimated_characters=len(draft.content),
                    estimated_words=len(draft.content.split()),
                    estimated_tokens=max(
                        1, round(len(draft.content) / CHARACTERS_PER_TOKEN_ESTIMATE)
                    ),
                )
                for index, draft in enumerate(drafts)
            ]

            pairs = derive_parent_child_pairs(drafts)
            for parent_index, child_index in pairs:
                chunks[child_index].parent_chunk_id = chunks[parent_index].id

            saved_chunks = await self._uow.chunks.add_many(chunks) if chunks else []

            metadata = [
                ChunkMetadata(
                    chunk_id=chunk.id,
                    chapter=draft.chapter,
                    topic=draft.topic,
                    section=draft.section,
                    heading_level=draft.heading_level,
                    page_start=draft.page_start,
                    page_end=draft.page_end,
                    chunk_type=draft.chunk_type,
                    source_engine=draft.source_engine,
                )
                for chunk, draft in zip(saved_chunks, drafts, strict=True)
            ]
            if metadata:
                await self._uow.chunk_metadata.add_many(metadata)

            relations = [
                ChunkRelation(
                    from_chunk_id=chunks[parent_index].id,
                    to_chunk_id=chunks[child_index].id,
                    relation_type=ChunkRelationType.PARENT_CHILD,
                )
                for parent_index, child_index in pairs
            ]
            if relations:
                await self._uow.chunk_relations.add_many(relations)

            job.complete(chunks_created=len(saved_chunks), degraded=degraded)
            await self._uow.jobs.save(job)
            await self._uow.commit()

    async def _fail_job(self, processing_job_id: UUID, error_message: str) -> bool:
        async with self._uow:
            job = await self._uow.jobs.get_by_id(processing_job_id)
            if job is None:
                return True
            exhausted = job.record_failure(error_message)
            await self._uow.jobs.save(job)
            await self._uow.commit()

        logger.warning(
            "chunking_job_processing_failed",
            job_id=str(processing_job_id),
            error=error_message,
            retries_exhausted=exhausted,
        )
        return exhausted
