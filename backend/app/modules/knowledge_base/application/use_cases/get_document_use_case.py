"""`GetDocumentUseCase` — poll a document's status. Mirrors `questions.
GetQuestionUseCase`'s "poll triggers completion" pattern: once the
linked OCR job completes, this submits the chunking job (`document_id`-
linked, closing the forward-compatible placeholder `chunking.
ProcessingJob.document_id` has carried since Milestone 5) and transitions
the document to `READY` once that chunking job itself completes.
Embedding Refresh remains a separate, explicit admin action (the
existing `POST /embeddings/jobs` against the resulting chunking job) —
not auto-triggered here, matching the milestone brief's own separate
naming of "Embedding Refresh" as its own admin feature.
"""

from uuid import UUID

from app.application.use_case import UseCase
from app.domain.enums import ProcessingStatus
from app.modules.chunking.application.dtos import (
    GetProcessingJobRequest,
    SubmitProcessingJobRequest,
)
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.application.use_cases.submit_use_case import SubmitProcessingJobUseCase
from app.modules.knowledge_base.application.dtos import DocumentSummary, GetDocumentRequest
from app.modules.knowledge_base.application.mapping import to_document_summary
from app.modules.knowledge_base.domain.entities import Document
from app.modules.knowledge_base.domain.enums import DocumentStatus
from app.modules.knowledge_base.domain.exceptions import DocumentNotFoundError
from app.modules.knowledge_base.infrastructure.unit_of_work import KnowledgeBaseUnitOfWork
from app.modules.ocr.application.dtos import GetOCRJobRequest
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase


class GetDocumentUseCase(UseCase[GetDocumentRequest, DocumentSummary]):
    def __init__(
        self,
        uow: KnowledgeBaseUnitOfWork,
        get_ocr_job_use_case: GetOCRJobUseCase,
        submit_processing_job_use_case: SubmitProcessingJobUseCase,
        get_processing_job_use_case: GetProcessingJobUseCase,
    ) -> None:
        self._uow = uow
        self._get_ocr_job_use_case = get_ocr_job_use_case
        self._submit_processing_job_use_case = submit_processing_job_use_case
        self._get_processing_job_use_case = get_processing_job_use_case

    async def execute(self, request: GetDocumentRequest) -> DocumentSummary:
        async with self._uow:
            document = await self._uow.documents.get_by_id(request.document_id)
        if document is None or document.tenant_id != request.tenant_id:
            raise DocumentNotFoundError(f"Document {request.document_id} not found")

        if document.status is DocumentStatus.PROCESSING:
            await self._advance(document, request.actor_id)

        return to_document_summary(document)

    async def _advance(self, document: Document, actor_id: UUID) -> None:
        if document.processing_job_id is None:
            await self._try_submit_chunking(document, actor_id)
        else:
            await self._try_complete_chunking(document, actor_id)

    async def _try_submit_chunking(self, document: Document, actor_id: UUID) -> None:
        assert document.source_ocr_job_id is not None
        ocr_job = await self._get_ocr_job_use_case.execute(
            GetOCRJobRequest(
                job_id=document.source_ocr_job_id,
                actor_id=actor_id,
                tenant_id=document.tenant_id,
                can_view_any=True,
            )
        )
        if ocr_job.job.status == ProcessingStatus.FAILED.value:
            document.mark_failed()
            await self._persist(document)
            return
        if ocr_job.job.status not in (
            ProcessingStatus.COMPLETED.value,
            ProcessingStatus.DEGRADED.value,
        ):
            return

        processing_job = await self._submit_processing_job_use_case.execute(
            SubmitProcessingJobRequest(
                actor_id=actor_id,
                tenant_id=document.tenant_id,
                ocr_job_id=document.source_ocr_job_id,
                document_id=document.id,
            )
        )
        document.processing_job_id = processing_job.id
        await self._persist(document)

    async def _try_complete_chunking(self, document: Document, actor_id: UUID) -> None:
        assert document.processing_job_id is not None
        processing_job = await self._get_processing_job_use_case.execute(
            GetProcessingJobRequest(
                job_id=document.processing_job_id,
                actor_id=actor_id,
                tenant_id=document.tenant_id,
                can_view_any=True,
            )
        )
        if processing_job.job.status == ProcessingStatus.FAILED.value:
            document.mark_failed()
            await self._persist(document)
        elif processing_job.job.status in (
            ProcessingStatus.COMPLETED.value,
            ProcessingStatus.DEGRADED.value,
        ):
            document.mark_ready(processing_job_id=document.processing_job_id)
            await self._persist(document)

    async def _persist(self, document: Document) -> None:
        async with self._uow:
            await self._uow.documents.save(document)
            await self._uow.commit()
