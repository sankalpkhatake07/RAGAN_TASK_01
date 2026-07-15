"""Poll a processing job's status/result (`GET /chunking/jobs/{job_id}`)."""

from app.application.use_case import UseCase
from app.modules.chunking.application.dtos import GetProcessingJobRequest, ProcessingJobDetail
from app.modules.chunking.application.mapping import to_chunk_summary, to_job_summary
from app.modules.chunking.domain.exceptions import ProcessingJobNotFoundError
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


class GetProcessingJobUseCase(UseCase[GetProcessingJobRequest, ProcessingJobDetail]):
    def __init__(self, uow: ChunkingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: GetProcessingJobRequest) -> ProcessingJobDetail:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or (job.created_by != request.actor_id and not request.can_view_any):
                raise ProcessingJobNotFoundError(f"Processing job {request.job_id} not found")

            chunks = await self._uow.chunks.list_for_job(request.job_id)
            metadata_by_chunk = await self._uow.chunk_metadata.list_for_job(request.job_id)

            return ProcessingJobDetail(
                job=to_job_summary(job),
                chunks=[
                    to_chunk_summary(chunk, metadata_by_chunk.get(chunk.id)) for chunk in chunks
                ],
            )
