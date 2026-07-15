"""Poll an embedding job's status/result (design explanation — REST
APIs: "Embedding Status")."""

from app.application.use_case import UseCase
from app.modules.embedding.application.dtos import EmbeddingJobSummary, GetEmbeddingJobRequest
from app.modules.embedding.application.mapping import to_job_summary
from app.modules.embedding.domain.exceptions import EmbeddingJobNotFoundError
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


class GetEmbeddingJobUseCase(UseCase[GetEmbeddingJobRequest, EmbeddingJobSummary]):
    def __init__(self, uow: EmbeddingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetEmbeddingJobRequest) -> EmbeddingJobSummary:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or (job.created_by != request.actor_id and not request.can_view_any):
                raise EmbeddingJobNotFoundError(f"Embedding job {request.job_id} not found")

            return to_job_summary(job)
