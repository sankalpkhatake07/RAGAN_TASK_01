"""In-process OCR background processing queue (this milestone's design
explanation, "Background Workers" section).

Backed by Starlette's `BackgroundTasks` — real, working, request-scoped
execution, not a stub. Bounded retry happens *within* one
`ProcessOCRJobUseCase.execute()` call (a direct recursive re-attempt, not
a re-enqueue through this port) specifically to avoid relying on
undefined behavior around mutating a `BackgroundTasks` instance's task
list while Starlette is still iterating it post-response. Designed so a
future platform-wide Redis Streams queue (`docs/ROADMAP.md` Milestone 5)
is a pure adapter swap behind `OCRProcessingQueuePort` — no call-site
changes in any use case.
"""

from collections.abc import Callable
from uuid import UUID

from fastapi import BackgroundTasks

from app.core.logging import get_logger
from app.modules.ocr.application.use_cases.process_job_use_case import ProcessOCRJobUseCase
from app.modules.ocr.domain.ports.processing_queue import OCRProcessingQueuePort

logger = get_logger(__name__)


class FastAPIBackgroundTaskProcessor(OCRProcessingQueuePort):
    def __init__(
        self,
        background_tasks: BackgroundTasks,
        processor_factory: Callable[[], ProcessOCRJobUseCase],
    ) -> None:
        self._background_tasks = background_tasks
        self._processor_factory = processor_factory

    async def enqueue(self, ocr_job_id: UUID) -> None:
        self._background_tasks.add_task(self._run, ocr_job_id)

    async def _run(self, ocr_job_id: UUID) -> None:
        try:
            processor = self._processor_factory()
            await processor.execute(ocr_job_id)
        except Exception:  # noqa: BLE001
            # Last-resort guard: `ProcessOCRJobUseCase.execute` already
            # catches and records every failure it can attribute to a
            # specific job; this only fires for something that broke
            # before/outside that handling (e.g. the factory itself).
            logger.error("ocr_background_processing_crashed", job_id=str(ocr_job_id), exc_info=True)
