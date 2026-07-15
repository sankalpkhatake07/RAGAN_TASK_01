"""List/history of a user's embedding jobs."""

from app.application.use_case import UseCase
from app.domain.enums import ProcessingStatus
from app.modules.embedding.application.dtos import EmbeddingJobSummary, ListEmbeddingJobsRequest
from app.modules.embedding.application.mapping import to_job_summary
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


class ListEmbeddingJobsUseCase(UseCase[ListEmbeddingJobsRequest, list[EmbeddingJobSummary]]):
    def __init__(self, uow: EmbeddingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: ListEmbeddingJobsRequest) -> list[EmbeddingJobSummary]:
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
