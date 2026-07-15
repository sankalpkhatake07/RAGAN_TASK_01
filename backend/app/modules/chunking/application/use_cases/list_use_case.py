"""List/history of a user's processing jobs (`GET /chunking/jobs`)."""

from app.application.use_case import UseCase
from app.domain.enums import ProcessingStatus
from app.modules.chunking.application.dtos import ListProcessingJobsRequest, ProcessingJobSummary
from app.modules.chunking.application.mapping import to_job_summary
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


class ListProcessingJobsUseCase(UseCase[ListProcessingJobsRequest, list[ProcessingJobSummary]]):
    def __init__(self, uow: ChunkingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListProcessingJobsRequest) -> list[ProcessingJobSummary]:
        status = ProcessingStatus(request.status) if request.status else None
        async with self._uow:
            jobs = await self._uow.jobs.list_for_user(
                request.actor_id,
                tenant_id=request.tenant_id,
                status=status,
                limit=request.limit,
                cursor=request.cursor,
            )
            return [to_job_summary(job) for job in jobs]
