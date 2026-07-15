"""Cancel a pending embedding job."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.embedding.application.dtos import CancelEmbeddingJobRequest
from app.modules.embedding.domain.enums import AuditAction
from app.modules.embedding.domain.exceptions import (
    EmbeddingJobNotCancellableError,
    EmbeddingJobNotFoundError,
)
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


class CancelEmbeddingJobUseCase(UseCase[CancelEmbeddingJobRequest, None]):
    def __init__(self, uow: EmbeddingUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: CancelEmbeddingJobRequest) -> None:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or job.created_by != request.actor_id:
                raise EmbeddingJobNotFoundError(f"Embedding job {request.job_id} not found")

            try:
                job.cancel()
            except ValueError as exc:
                raise EmbeddingJobNotCancellableError(str(exc)) from exc

            await self._uow.jobs.save(job)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_CANCELLED.value,
                    target_type="embedding_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()
