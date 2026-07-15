"""Submit an OCR job's output for chunking (design explanation — Database
Changes / API Changes: `POST /chunking/jobs`).

Reuses OCR's already-published `GetOCRJobUseCase` (an application-layer
interface, not an infrastructure/domain internal) for both the
ownership check and the "is the source actually ready" check, rather
than reaching into `app.modules.ocr`'s repositories directly
(CODING_STANDARDS.md §3: modules depend on each other's published
application layer only).
"""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.domain.ports.queue_port import QueuePort
from app.modules.chunking.application.dtos import ProcessingJobSummary, SubmitProcessingJobRequest
from app.modules.chunking.application.mapping import to_job_summary
from app.modules.chunking.domain.entities import ProcessingJob
from app.modules.chunking.domain.enums import AuditAction, ChunkingStrategy
from app.modules.chunking.domain.exceptions import SourceNotReadyError
from app.modules.chunking.infrastructure.task_names import PROCESS_CHUNKING_JOB_TASK
from app.modules.chunking.infrastructure.unit_of_work import ChunkingUnitOfWork
from app.modules.ocr.application.dtos import GetOCRJobRequest
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase

_READY_OCR_STATUSES = {ProcessingStatus.COMPLETED.value, ProcessingStatus.DEGRADED.value}


class SubmitProcessingJobUseCase(UseCase[SubmitProcessingJobRequest, ProcessingJobSummary]):
    def __init__(
        self,
        uow: ChunkingUnitOfWork,
        ocr_get_use_case: GetOCRJobUseCase,
        queue: QueuePort,
    ) -> None:
        self._uow = uow
        self._ocr_get_use_case = ocr_get_use_case
        self._queue = queue

    async def execute(self, request: SubmitProcessingJobRequest) -> ProcessingJobSummary:
        ocr_detail = await self._ocr_get_use_case.execute(
            GetOCRJobRequest(
                job_id=request.ocr_job_id,
                actor_id=request.actor_id,
                tenant_id=request.tenant_id,
                can_view_any=False,
            )
        )
        if ocr_detail.job.status not in _READY_OCR_STATUSES:
            raise SourceNotReadyError(
                f"OCR job {request.ocr_job_id} is not yet in a chunkable state "
                f"(status={ocr_detail.job.status!r})"
            )

        async with self._uow:
            job = await self._uow.jobs.add(
                ProcessingJob(
                    tenant_id=request.tenant_id,
                    ocr_job_id=request.ocr_job_id,
                    document_id=request.document_id,
                    chunking_strategy=ChunkingStrategy(request.chunking_strategy),
                    created_by=request.actor_id,
                )
            )
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_SUBMITTED.value,
                    target_type="processing_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()

        await self._queue.enqueue(PROCESS_CHUNKING_JOB_TASK, {"processing_job_id": str(job.id)})
        return to_job_summary(job)
