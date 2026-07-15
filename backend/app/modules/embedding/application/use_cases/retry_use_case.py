"""Retry a failed/degraded embedding job — the Dead Letter Queue replay
action."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.queue_port import QueuePort
from app.modules.embedding.application.dtos import EmbeddingJobSummary, RetryEmbeddingJobRequest
from app.modules.embedding.application.mapping import to_job_summary
from app.modules.embedding.domain.enums import AuditAction
from app.modules.embedding.domain.exceptions import (
    EmbeddingJobNotFoundError,
    EmbeddingJobNotRetryableError,
)
from app.modules.embedding.infrastructure.task_names import PROCESS_EMBEDDING_JOB_TASK
from app.modules.embedding.infrastructure.unit_of_work import EmbeddingUnitOfWork


class RetryEmbeddingJobUseCase(UseCase[RetryEmbeddingJobRequest, EmbeddingJobSummary]):
    def __init__(self, uow: EmbeddingUnitOfWork, queue: QueuePort) -> None:
        self._uow = uow
        self._queue = queue

    async def execute(self, request: RetryEmbeddingJobRequest) -> EmbeddingJobSummary:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or job.created_by != request.actor_id:
                raise EmbeddingJobNotFoundError(f"Embedding job {request.job_id} not found")

            try:
                job.retry()
            except ValueError as exc:
                raise EmbeddingJobNotRetryableError(str(exc)) from exc

            await self._uow.jobs.save(job)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_RETRIED.value,
                    target_type="embedding_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()

        await self._queue.enqueue(PROCESS_EMBEDDING_JOB_TASK, {"embedding_job_id": str(job.id)})
        return to_job_summary(job)
