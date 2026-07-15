"""Retry a failed/degraded OCR job (new — `POST /ocr/jobs/{job_id}/retry`,
this milestone's Dead Letter Queue replay action, see the design
explanation's Background Workers section)."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ocr.application.dtos import OCRJobSummary, RetryOCRJobRequest
from app.modules.ocr.application.mapping import to_job_summary
from app.modules.ocr.domain.enums import AuditAction
from app.modules.ocr.domain.exceptions import OCRJobNotFoundError, OCRJobNotRetryableError
from app.modules.ocr.domain.ports.processing_queue import OCRProcessingQueuePort
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


class RetryOCRJobUseCase(UseCase[RetryOCRJobRequest, OCRJobSummary]):
    def __init__(self, uow: OCRUnitOfWork, processing_queue: OCRProcessingQueuePort) -> None:
        self._uow = uow
        self._processing_queue = processing_queue

    async def execute(self, request: RetryOCRJobRequest) -> OCRJobSummary:
        async with self._uow:
            # Locked read: two concurrent retry requests for the same job
            # must serialize, not race — the second one blocks until the
            # first's transaction commits, then correctly observes
            # `status == QUEUED` and raises `OCRJobNotRetryableError`
            # rather than both transitioning the job and enqueueing it
            # twice (RELEASE_VALIDATION_REPORT.md Phase 2).
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id, for_update=True
            )
            if job is None or job.user_id != request.actor_id:
                raise OCRJobNotFoundError(f"OCR job {request.job_id} not found")

            try:
                job.retry()
            except ValueError as exc:
                raise OCRJobNotRetryableError(str(exc)) from exc

            await self._uow.jobs.save(job)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_RETRIED.value,
                    target_type="ocr_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()

        await self._processing_queue.enqueue(job.id)
        return to_job_summary(job)
