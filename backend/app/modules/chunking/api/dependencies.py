"""FastAPI `Depends` providers for the chunking module.

Every use case is constructed here, per request, from the composition
root's adapters (`app.core.container.Container`) — routers depend on
these functions, never on a concrete adapter or the container itself
(ARCHITECTURE.md §6). Mirrors `app.modules.ocr.api.dependencies`, with
the one Milestone-5 architectural improvement: the request-scoped queue
adapter now implements the module-agnostic `QueuePort`
(`BackgroundTasksQueueAdapter` + `Container.task_registry`), not a
module-specific processing-queue port.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container, get_queue_port
from app.core.container import Container
from app.domain.ports.queue_port import QueuePort
from app.modules.chunking.application.use_cases.cancel_use_case import CancelProcessingJobUseCase
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.application.use_cases.list_use_case import ListProcessingJobsUseCase
from app.modules.chunking.application.use_cases.retry_use_case import RetryProcessingJobUseCase
from app.modules.chunking.application.use_cases.submit_use_case import SubmitProcessingJobUseCase
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]


def get_chunking_uow(container: ContainerDep) -> ChunkingUnitOfWork:
    return ChunkingUnitOfWork(container.db_session_factory)


ChunkingUowDep = Annotated[ChunkingUnitOfWork, Depends(get_chunking_uow)]


QueueDep = Annotated[QueuePort, Depends(get_queue_port)]


def get_ocr_get_use_case(container: ContainerDep) -> GetOCRJobUseCase:
    return GetOCRJobUseCase(OCRUnitOfWork(container.db_session_factory))


def get_submit_use_case(
    uow: ChunkingUowDep,
    ocr_get_use_case: Annotated[GetOCRJobUseCase, Depends(get_ocr_get_use_case)],
    queue: QueueDep,
) -> SubmitProcessingJobUseCase:
    return SubmitProcessingJobUseCase(uow, ocr_get_use_case, queue)


def get_get_use_case(uow: ChunkingUowDep) -> GetProcessingJobUseCase:
    return GetProcessingJobUseCase(uow)


def get_list_use_case(uow: ChunkingUowDep) -> ListProcessingJobsUseCase:
    return ListProcessingJobsUseCase(uow)


def get_cancel_use_case(uow: ChunkingUowDep) -> CancelProcessingJobUseCase:
    return CancelProcessingJobUseCase(uow)


def get_retry_use_case(uow: ChunkingUowDep, queue: QueueDep) -> RetryProcessingJobUseCase:
    return RetryProcessingJobUseCase(uow, queue)
