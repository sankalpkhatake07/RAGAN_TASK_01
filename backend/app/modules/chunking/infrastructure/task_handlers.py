"""Registers this module's `QueuePort` task handlers against the
composition root's `TaskRegistry` (`app.core.container.build_container`).

This is the one place a future Celery/RabbitMQ/Arq adapter swap touches:
the handler function bodies stay identical, only *how* they get invoked
(in-process `BackgroundTasksQueueAdapter` today vs. a real worker process
picking up a queued message) changes — no application-layer or use-case
code changes.
"""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from app.core.logging import get_logger
from app.modules.chunking.application.use_cases.process_job_use_case import (
    ProcessChunkingJobUseCase,
)
from app.modules.chunking.infrastructure.task_names import PROCESS_CHUNKING_JOB_TASK
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork

if TYPE_CHECKING:
    from app.core.container import Container

logger = get_logger(__name__)


def register_chunking_task_handlers(container: "Container") -> None:
    async def _handle_process_job(payload: dict[str, Any]) -> None:
        processing_job_id = UUID(payload["processing_job_id"])
        use_case = ProcessChunkingJobUseCase(
            ChunkingUnitOfWork(container.db_session_factory),
            GetOCRJobUseCase(OCRUnitOfWork(container.db_session_factory)),
            max_chunk_characters=container.settings.chunking_max_chunk_characters,
            overlap_ratio=container.settings.chunking_overlap_ratio,
        )
        try:
            await use_case.execute(processing_job_id)
        except Exception:  # noqa: BLE001
            # Last-resort guard: `ProcessChunkingJobUseCase.execute`
            # already catches and records every failure it can attribute
            # to a specific job; this only fires for something that broke
            # before/outside that handling.
            logger.error(
                "chunking_task_handler_crashed",
                processing_job_id=str(processing_job_id),
                exc_info=True,
            )

    container.task_registry.register(PROCESS_CHUNKING_JOB_TASK, _handle_process_job)
