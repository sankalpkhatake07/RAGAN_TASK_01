"""Cancel a pending OCR job (`API_SPEC.md` §3 `DELETE /ocr/jobs/{job_id}`)."""

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ocr.application.dtos import CancelOCRJobRequest
from app.modules.ocr.domain.enums import AuditAction
from app.modules.ocr.domain.exceptions import OCRJobNotCancellableError, OCRJobNotFoundError
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


class CancelOCRJobUseCase(UseCase[CancelOCRJobRequest, None]):
    def __init__(self, uow: OCRUnitOfWork) -> None:
        self._uow = uow

    async def execute(self, request: CancelOCRJobRequest) -> None:
        async with self._uow:
            job = await self._uow.jobs.get_by_id_for_tenant(
                request.job_id, tenant_id=request.tenant_id
            )
            if job is None or job.user_id != request.actor_id:
                raise OCRJobNotFoundError(f"OCR job {request.job_id} not found")

            try:
                job.cancel()
            except ValueError as exc:
                raise OCRJobNotCancellableError(str(exc)) from exc

            await self._uow.jobs.save(job)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_CANCELLED.value,
                    target_type="ocr_job",
                    target_id=job.id,
                )
            )
            await self._uow.commit()
