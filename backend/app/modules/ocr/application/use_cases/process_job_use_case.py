"""The core OCR processing pipeline (`OCR_DESIGN.md` §2-§9) — preprocess
→ engine routing/fallback → region persistence → result aggregation.

Invoked by the background processor (`app.modules.ocr.infrastructure.
background_processor`) for one `OCRJob` at a time, never called directly
from an API route. Every step follows the design explanation's stated
scope: whole-page engine fallback (not per-region, since the engines
process a full image at once — a documented adaptation of
`OCR_DESIGN.md` §9's per-region retry model), heuristic region typing
(§4's classifier is out of scope for this milestone), bounded retry with
the terminal `FAILED` status as the Dead Letter Queue.
"""

import asyncio
import io
from decimal import Decimal
from uuid import UUID

from PIL import Image

from app.core.logging import get_logger
from app.domain.enums import ProcessingStatus
from app.domain.ports.object_storage_port import ObjectStoragePort
from app.modules.ocr.domain.entities import BoundingBox, OCRJob, OCRPage, OCRRegion, OCRResult
from app.modules.ocr.domain.enums import OCREngine, SourceFileType
from app.modules.ocr.domain.ports.engine import (
    DetectedTextBlock,
    OCREngineAdapterPort,
    OCREngineUnavailableError,
)
from app.modules.ocr.infrastructure.pdf_rendering import render_pdf_pages
from app.modules.ocr.infrastructure.preprocessing import PreprocessingError, preprocess_pipeline
from app.modules.ocr.infrastructure.region_classification import classify_region_type
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork

logger = get_logger(__name__)


class ProcessOCRJobUseCase:
    """Not a `UseCase[RequestT, ResponseT]` — this is a worker-invoked
    pipeline, not an API-triggered request/response operation, so it
    doesn't implement the API-facing base interface every other use case
    does."""

    def __init__(
        self,
        uow: OCRUnitOfWork,
        object_storage: ObjectStoragePort,
        engines: list[OCREngineAdapterPort],
        *,
        min_resolution_px: int,
        low_confidence_threshold: Decimal,
        engine_timeout_seconds: int,
        max_parallel_pages: int,
    ) -> None:
        self._uow = uow
        self._object_storage = object_storage
        self._engines = engines
        self._min_resolution_px = min_resolution_px
        self._low_confidence_threshold = low_confidence_threshold
        self._engine_timeout_seconds = engine_timeout_seconds
        self._semaphore = asyncio.Semaphore(max_parallel_pages)

    async def execute(self, ocr_job_id: UUID) -> None:
        # `page_images`/`acquisition_failed`/`retries_exhausted` are read
        # after the `async with` block below exits — a recursive
        # `self.execute(...)` call must never happen while still inside
        # that block, since it re-enters `async with self._uow:` on the
        # *same* `SqlAlchemyUnitOfWork` instance; that inner call's
        # `__aexit__` closes and nulls out the shared session, so the
        # outer block's own `__aexit__` (running after the recursive call
        # returns) then finds no session left to commit/rollback and
        # raises `RuntimeError("UnitOfWork used outside of an 'async
        # with' block")`. Recursing only after this block has fully
        # exited (matching the page-processing exception handler further
        # below) avoids that entirely.
        page_images: list[bytes] = []
        acquisition_failed = False
        retries_exhausted = False

        async with self._uow:
            # Locked read: guarantees only one worker invocation can pick
            # up this job at a time, whether it's this job's first attempt,
            # an automatic in-process retry after a transient failure, or
            # a manual admin-triggered `/retry` reprocess — all three
            # re-enter here with `status == QUEUED`.
            job = await self._uow.jobs.get_by_id_locked(ocr_job_id)
            if job is None or job.is_cancelled or job.status != ProcessingStatus.QUEUED:
                return

            # Acquire and decode the source *before* touching any prior
            # attempt's rows: existing successful OCR results must not be
            # destroyed before replacement processing is actually ready
            # to take their place. A download or render failure here
            # (missing/unreachable source object, corrupt file) leaves
            # the previous attempt's pages/results completely untouched.
            try:
                source_bytes = await self._object_storage.download(job.source_storage_key)
                page_images = (
                    render_pdf_pages(source_bytes)
                    if job.source_file_type == SourceFileType.PDF
                    else [source_bytes]
                )
            except Exception as exc:  # noqa: BLE001
                acquisition_failed = True
                retries_exhausted = self._fail_job(job, str(exc))
                await self._uow.jobs.save(job)
                await self._uow.commit()
            else:
                # Only now, with a decoded replacement page set in hand,
                # clear the prior attempt's pages/regions/results — so the
                # new attempt's inserts never collide with the old
                # attempt's rows on `uq_ocr_pages_job_id_page_number` /
                # `ocr_results.ocr_job_id`'s uniqueness. Deleting pages
                # cascades to their regions (`ON DELETE CASCADE`).
                # Committed atomically with `start_processing()`: if this
                # transaction doesn't commit, nothing is lost — the job
                # simply stays `QUEUED` for a future attempt with its
                # prior artifacts intact.
                await self._uow.pages.delete_for_job(ocr_job_id)
                await self._uow.results.delete_for_job(ocr_job_id)
                job.start_processing(pages_total=len(page_images))
                await self._uow.jobs.save(job)
                await self._uow.commit()

        if acquisition_failed:
            if not retries_exhausted:
                await self.execute(ocr_job_id)
            return

        try:
            page_outcomes = await asyncio.gather(
                *(
                    self._process_page(ocr_job_id, index + 1, image_bytes)
                    for index, image_bytes in enumerate(page_images)
                )
            )
        except Exception as exc:  # noqa: BLE001
            exhausted = True
            async with self._uow:
                job = await self._uow.jobs.get_by_id(ocr_job_id)
                if job is not None:
                    exhausted = self._fail_job(job, str(exc))
                    await self._uow.jobs.save(job)
                await self._uow.commit()
            if not exhausted:
                await self.execute(ocr_job_id)
            return

        all_confidences = [c for outcome in page_outcomes for c in outcome.confidences]
        engines_used = sorted({e for outcome in page_outcomes for e in outcome.engines_used})
        language_detected = next(
            (outcome.language for outcome in page_outcomes if outcome.language), None
        )
        overall_confidence = min(all_confidences) if all_confidences else Decimal("0")
        degraded = any(outcome.degraded for outcome in page_outcomes)
        warnings = [w for outcome in page_outcomes for w in outcome.warnings]
        full_text = "\n\n".join(outcome.full_text for outcome in page_outcomes if outcome.full_text)
        region_count = sum(outcome.region_count for outcome in page_outcomes)

        async with self._uow:
            job = await self._uow.jobs.get_by_id(ocr_job_id)
            if job is None:
                return
            job.complete(
                overall_confidence=overall_confidence,
                language_detected=language_detected,
                engine_used=engines_used,
                warnings=warnings,
                degraded=degraded,
            )
            await self._uow.jobs.save(job)
            await self._uow.results.add(
                OCRResult(
                    ocr_job_id=ocr_job_id,
                    full_text=full_text,
                    overall_confidence=overall_confidence,
                    language=language_detected,
                    page_count=len(page_images),
                    region_count=region_count,
                    warnings=warnings,
                )
            )
            await self._uow.commit()

    def _fail_job(self, job: OCRJob, error_message: str) -> bool:
        """Record a failure on `job`. Returns whether retries are now
        exhausted (terminal `FAILED`) — the caller re-enqueues
        immediately if not (this milestone's bounded-retry strategy has
        no delay/backoff scheduler behind it yet, an honest
        simplification pending Milestone 5's real queue infrastructure)."""

        exhausted = job.record_failure(error_message)
        logger.warning(
            "ocr_job_processing_failed",
            job_id=str(job.id),
            error=error_message,
            retries_exhausted=exhausted,
        )
        return exhausted

    async def _process_page(
        self, ocr_job_id: UUID, page_number: int, image_bytes: bytes
    ) -> "_PageOutcome":
        async with self._semaphore:
            try:
                preprocessed = await asyncio.to_thread(
                    preprocess_pipeline, image_bytes, min_resolution_px=self._min_resolution_px
                )
            except PreprocessingError:
                preprocessed = (
                    image_bytes  # fall back to the raw image rather than failing the page
                )

            blocks, engine_used, language, page_degraded = await self._recognize_with_fallback(
                preprocessed
            )

        async with self._uow:
            with Image.open(io.BytesIO(preprocessed)) as pil_image:
                width, height = pil_image.size

            page = await self._uow.pages.add(
                OCRPage(
                    ocr_job_id=ocr_job_id, page_number=page_number, width_px=width, height_px=height
                )
            )

            regions: list[OCRRegion] = []
            for order, block in enumerate(blocks):
                region_type = classify_region_type(block.text)
                x0, y0, x1, y1 = block.bounding_box
                regions.append(
                    await self._uow.regions.add(
                        OCRRegion(
                            ocr_page_id=page.id,
                            region_type=region_type,
                            text=block.text,
                            bounding_box=BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1),
                            confidence=block.confidence,
                            reading_order=order,
                            engine_used=engine_used,
                        )
                    )
                )

            job = await self._uow.jobs.get_by_id(ocr_job_id)
            if job is not None:
                job.record_page_completed()
                await self._uow.jobs.save(job)
            await self._uow.commit()

        warnings = [f"low_confidence_page:{page_number}"] if page_degraded else []
        return _PageOutcome(
            confidences=[r.confidence for r in regions],
            engines_used=[engine_used.value],
            language=language,
            degraded=page_degraded,
            warnings=warnings,
            full_text="\n".join(b.text for b in blocks),
            region_count=len(regions),
        )

    async def _recognize_with_fallback(
        self, image_bytes: bytes
    ) -> tuple[list[DetectedTextBlock], OCREngine, str | None, bool]:
        last_blocks: list[DetectedTextBlock] = []
        last_engine: OCREngine | None = self._engines[-1].engine if self._engines else None
        last_language: str | None = None

        for engine in self._engines:
            try:
                result = await asyncio.wait_for(
                    engine.recognize(image_bytes), timeout=self._engine_timeout_seconds
                )
            except OCREngineUnavailableError:
                continue
            except TimeoutError:
                logger.warning("ocr_engine_timeout", engine=engine.engine.value)
                continue

            last_blocks = result.blocks
            last_engine = result.engine
            last_language = result.language_detected

            if not result.blocks:
                continue
            mean_confidence = sum(b.confidence for b in result.blocks) / len(result.blocks)
            if mean_confidence >= self._low_confidence_threshold:
                return result.blocks, result.engine, result.language_detected, False

        # Every engine either failed or returned below-threshold
        # confidence — use the last successful (or empty) result and flag
        # the page as degraded rather than failing the whole job
        # (`OCR_DESIGN.md` §11's "job marked degraded if all engines
        # exhausted").
        degraded = True
        if last_engine is None:
            last_engine = OCREngine.TESSERACT
        return last_blocks, last_engine, last_language, degraded


class _PageOutcome:
    def __init__(
        self,
        *,
        confidences: list[Decimal],
        engines_used: list[str],
        language: str | None,
        degraded: bool,
        warnings: list[str],
        full_text: str,
        region_count: int,
    ) -> None:
        self.confidences = confidences
        self.engines_used = engines_used
        self.language = language
        self.degraded = degraded
        self.warnings = warnings
        self.full_text = full_text
        self.region_count = region_count
