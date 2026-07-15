"""Submit an image/PDF for OCR (`API_SPEC.md` §3 `POST /ocr/jobs`).

Owns exactly one `OCRUnitOfWork` transaction and writes its audit trail
inside it (CODING_STANDARDS.md §19), mirroring every prior module.
"""

import hashlib

from app.application.use_case import UseCase
from app.domain.audit_log_entry import AuditLogEntry
from app.domain.enums import ProcessingStatus
from app.domain.ports.object_storage_port import ObjectStoragePort
from app.domain.ports.virus_scan_port import ScanVerdict, VirusScanPort
from app.modules.ocr.application.dtos import OCRJobSummary, SubmitOCRJobRequest
from app.modules.ocr.application.mapping import to_job_summary
from app.modules.ocr.domain.entities import OCRJob
from app.modules.ocr.domain.enums import AuditAction
from app.modules.ocr.domain.exceptions import (
    FileTooLargeError,
    MalwareDetectedError,
    UnsupportedFileTypeError,
)
from app.modules.ocr.domain.ports.processing_queue import OCRProcessingQueuePort
from app.modules.ocr.infrastructure.file_validation import detect_file_type
from app.modules.ocr.infrastructure.unit_of_work import OCRUnitOfWork


class SubmitOCRJobUseCase(UseCase[SubmitOCRJobRequest, OCRJobSummary]):
    def __init__(
        self,
        uow: OCRUnitOfWork,
        object_storage: ObjectStoragePort,
        virus_scan: VirusScanPort,
        processing_queue: OCRProcessingQueuePort,
        *,
        max_upload_size_bytes: int,
    ) -> None:
        self._uow = uow
        self._object_storage = object_storage
        self._virus_scan = virus_scan
        self._processing_queue = processing_queue
        self._max_upload_size_bytes = max_upload_size_bytes

    async def execute(self, request: SubmitOCRJobRequest) -> OCRJobSummary:
        if len(request.file_content) > self._max_upload_size_bytes:
            raise FileTooLargeError(
                f"File exceeds the maximum upload size of {self._max_upload_size_bytes} bytes"
            )

        file_type = detect_file_type(request.file_content)
        if file_type is None:
            raise UnsupportedFileTypeError(
                "Uploaded file does not match a supported format's magic bytes"
            )

        sha256_hash = hashlib.sha256(request.file_content).hexdigest()

        scan_result = await self._virus_scan.scan(request.file_content)
        if scan_result.verdict == ScanVerdict.INFECTED:
            async with self._uow:
                await self._uow.audit_logs.add(
                    AuditLogEntry(
                        tenant_id=request.tenant_id,
                        actor_id=request.actor_id,
                        action=AuditAction.MALWARE_DETECTED.value,
                        target_type="ocr_upload",
                        target_id=None,
                        metadata={"file_name": request.file_name, "sha256": sha256_hash},
                    )
                )
                await self._uow.commit()
            raise MalwareDetectedError(
                f"Uploaded file was flagged by malware scanning ({scan_result.signature})"
            )

        async with self._uow:
            cached_job = await self._uow.jobs.get_by_source_hash(
                sha256_hash, tenant_id=request.tenant_id
            )
            if (
                cached_job is not None
                and cached_job.user_id == request.actor_id
                and cached_job.status in (ProcessingStatus.COMPLETED, ProcessingStatus.DEGRADED)
            ):
                # `OCR_DESIGN.md` §10 — a re-submitted identical image
                # short-circuits to the prior result instead of
                # re-running inference. Scoped to the *same* submitter,
                # not just the same tenant: two different users
                # uploading byte-identical content (a shared textbook
                # page is a realistic case, not just a contrived one)
                # must never have one user silently handed a job/result
                # that actually belongs to another user's account.
                return to_job_summary(cached_job)

            tenant_segment = str(request.tenant_id) if request.tenant_id else "shared"
            storage_key = (
                f"ocr-uploads/{tenant_segment}/{request.actor_id}/"
                f"{sha256_hash}.{file_type.value}"
            )
            await self._object_storage.upload(
                storage_key, request.file_content, content_type=request.declared_content_type
            )

            job = await self._uow.jobs.add(
                OCRJob(
                    tenant_id=request.tenant_id,
                    user_id=request.actor_id,
                    question_id=request.question_id,
                    source_file_type=file_type,
                    source_storage_key=storage_key,
                    source_mime_type=request.declared_content_type,
                    source_file_size_bytes=len(request.file_content),
                    source_sha256_hash=sha256_hash,
                    hint_subject=request.hint_subject,
                )
            )

            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action=AuditAction.JOB_SUBMITTED.value,
                    target_type="ocr_job",
                    target_id=job.id,
                    metadata={"file_name": request.file_name, "sha256": sha256_hash},
                )
            )
            await self._uow.commit()

        await self._processing_queue.enqueue(job.id)
        return to_job_summary(job)
