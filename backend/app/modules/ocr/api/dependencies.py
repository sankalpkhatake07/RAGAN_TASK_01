"""FastAPI `Depends` providers for the OCR module.

Every use case is constructed here, per request, from the composition
root's adapters (`app.core.container.Container`) — routers depend on
these functions, never on a concrete adapter or the container itself
(ARCHITECTURE.md §6). Mirrors every prior module's established pattern,
with one addition: the background processing queue is necessarily
request-scoped (it wraps FastAPI's `BackgroundTasks`), unlike every other
`Container` singleton.
"""

from decimal import Decimal
from typing import Annotated

from fastapi import BackgroundTasks, Depends

from app.api.dependencies import get_container
from app.core.container import Container
from app.modules.ocr.application.use_cases.cancel_use_case import CancelOCRJobUseCase
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.application.use_cases.list_use_case import ListOCRJobsUseCase
from app.modules.ocr.application.use_cases.process_job_use_case import ProcessOCRJobUseCase
from app.modules.ocr.application.use_cases.retry_use_case import RetryOCRJobUseCase
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase
from app.modules.ocr.infrastructure.background_processor import FastAPIBackgroundTaskProcessor
from app.modules.ocr.infrastructure.engine_chain import build_engine_chain
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_ocr_uow(container: ContainerDep) -> OCRUnitOfWork:
    return OCRUnitOfWork(container.db_session_factory)


OCRUowDep = Annotated[OCRUnitOfWork, Depends(get_ocr_uow)]


def get_processing_queue(
    background_tasks: BackgroundTasks, container: ContainerDep
) -> FastAPIBackgroundTaskProcessor:
    def _build_processor() -> ProcessOCRJobUseCase:
        # A *new* `OCRUnitOfWork` (and therefore a fresh DB session) per
        # background invocation — the request's own session may already
        # be closed by the time this runs post-response.
        return ProcessOCRJobUseCase(
            OCRUnitOfWork(container.db_session_factory),
            container.object_storage,
            build_engine_chain(container.settings),
            min_resolution_px=container.settings.ocr_min_resolution_px,
            low_confidence_threshold=Decimal(str(container.settings.ocr_low_confidence_threshold)),
            engine_timeout_seconds=container.settings.ocr_engine_timeout_seconds,
            max_parallel_pages=container.settings.ocr_max_parallel_pages,
        )

    return FastAPIBackgroundTaskProcessor(background_tasks, _build_processor)


ProcessingQueueDep = Annotated[FastAPIBackgroundTaskProcessor, Depends(get_processing_queue)]


def get_submit_use_case(
    uow: OCRUowDep, container: ContainerDep, processing_queue: ProcessingQueueDep
) -> SubmitOCRJobUseCase:
    return SubmitOCRJobUseCase(
        uow,
        container.object_storage,
        container.virus_scan,
        processing_queue,
        max_upload_size_bytes=container.settings.ocr_max_upload_size_mb * 1024 * 1024,
    )


def get_get_use_case(uow: OCRUowDep) -> GetOCRJobUseCase:
    return GetOCRJobUseCase(uow)


def get_list_use_case(uow: OCRUowDep) -> ListOCRJobsUseCase:
    return ListOCRJobsUseCase(uow)


def get_cancel_use_case(uow: OCRUowDep) -> CancelOCRJobUseCase:
    return CancelOCRJobUseCase(uow)


def get_retry_use_case(uow: OCRUowDep, processing_queue: ProcessingQueueDep) -> RetryOCRJobUseCase:
    return RetryOCRJobUseCase(uow, processing_queue)
