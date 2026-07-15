"""Retry a failed/degraded processing job — the Dead Letter Queue replay
action (`POST /chunking/jobs/{job_id}/retry`)."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.ports.queue_port import QueuePort
from app.modules.chunking.application.dtos import ProcessingJobSummary, RetryProcessingJobRequest
from app.modules.chunking.application.mapping import to_job_summary
from app.modules.chunking.domain.enums import AuditAction
from app.modules.chunking.domain.exceptions import (
    ProcessingJobNotFoundError,
    ProcessingJobNotRetryableError,
)
from app.modules.chunking.infrastructure.task_names import PROCESS_CHUNKING_JOB_TASK
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork


class RetryProcessingJobUseCase(UseCase[RetryProcessingJobRequest, ProcessingJobSummary]):
    def __init__(self, uow: ChunkingUnitOfWork, queue: QueuePort) -> None:
        self._uow = uow
        self._queue = queue

    async def execute(self, request: RetryProcessingJobRequest) -> ProcessingJobSummary:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or job.created_by != request.actor_id:
                raise ProcessingJobNotFoundError(f"Processing job {request.job_id} not found")

            try:
                job.retry()
            except ValueError as exc:
                raise ProcessingJobNotRetryableError(str(exc)) from exc

            await self._uow.jobs.save(job)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_RETRIED.value,
                    target_type="processing_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()

        await self._queue.enqueue(PROCESS_CHUNKING_JOB_TASK, {"processing_job_id": str(job.id)})
        return to_job_summary(job)
