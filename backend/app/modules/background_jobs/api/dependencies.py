"""FastAPI `Depends` providers for the `background_jobs` (Dead Letter
Queue) module. Mirrors the shape every other module's own
`api/dependencies.py` follows — every use case constructed here, per
request, from the composition root's adapters, never inside the router.
"""

from typing import Annotated

from fastapi import Depends

from app.api.dependencies import get_container, get_queue_port
from app.core.container import Container
from app.domain.ports.queue_port import QueuePort
from app.modules.background_jobs.application.use_cases.dead_letter_use_cases import (
    ListDeadLettersUseCase,
    ReplayDeadLetterUseCase,
)
from app.modules.background_jobs.infrastructure.unit_of_work import BackgroundJobsUnitOfWork

ContainerDep = Annotated[Container, Depends(get_container)]
QueueDep = Annotated[QueuePort, Depends(get_queue_port)]


def get_background_jobs_uow(container: ContainerDep) -> BackgroundJobsUnitOfWork:
    return BackgroundJobsUnitOfWork(container.db_session_factory)


BackgroundJobsUowDep = Annotated[BackgroundJobsUnitOfWork, Depends(get_background_jobs_uow)]


def get_list_dead_letters_use_case(uow: BackgroundJobsUowDep) -> ListDeadLettersUseCase:
    return ListDeadLettersUseCase(uow)


def get_replay_dead_letter_use_case(
    uow: BackgroundJobsUowDep, queue: QueueDep
) -> ReplayDeadLetterUseCase:
    return ReplayDeadLetterUseCase(uow, queue)
