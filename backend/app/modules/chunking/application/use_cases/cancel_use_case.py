"""Cancel a pending processing job (`DELETE /chunking/jobs/{job_id}`)."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.chunking.application.dtos import CancelProcessingJobRequest
from app.modules.chunking.domain.enums import AuditAction
from app.modules.chunking.domain.exceptions import (
    ProcessingJobNotCancellableError,
    ProcessingJobNotFoundError,
)
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


class CancelProcessingJobUseCase(UseCase[CancelProcessingJobRequest, None]):
    def __init__(self, uow: ChunkingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: CancelProcessingJobRequest) -> None:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or job.created_by != request.actor_id:
                raise ProcessingJobNotFoundError(f"Processing job {request.job_id} not found")

            try:
                job.cancel()
            except ValueError as exc:
                raise ProcessingJobNotCancellableError(str(exc)) from exc

            await self._uow.jobs.save(job)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_CANCELLED.value,
                    target_type="processing_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()
