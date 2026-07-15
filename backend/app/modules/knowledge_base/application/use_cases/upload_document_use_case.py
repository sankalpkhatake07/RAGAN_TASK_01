"""`UploadDocumentUseCase` — Document Upload + Document Versioning
(Milestone 12, Admin Features). Creates a `Document` catalog/version
entry, then submits the uploaded file as an OCR job via the already-
existing `SubmitOCRJobUseCase`. If a document with the same `title`
already exists for this tenant, the new upload becomes the next
`version` and the previous latest version is marked `superseded` — the
same versioning invariant `DATABASE.md` documented for `documents` since
Milestone 0 ("the previous version's chunks remain queryable... but are
excluded from new retrieval") but never had a real module to enforce
until now.
"""

from app.application.use_case import UseCase
from app.modules.knowledge_base.application.dtos import DocumentSummary, UploadDocumentRequest
from app.modules.knowledge_base.application.mapping import to_document_summary
from app.modules.knowledge_base.domain.entities import Document
from app.modules.knowledge_base.infrastructure.unit_of_work import KnowledgeBaseUnitOfWork
from app.modules.ocr.application.dtos import SubmitOCRJobRequest
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase


class UploadDocumentUseCase(UseCase[UploadDocumentRequest, DocumentSummary]):
    def __init__(
        self, uow: KnowledgeBaseUnitOfWork, submit_ocr_job_use_case: SubmitOCRJobUseCase
    ) -> None:
        self._uow = uow
        self._submit_ocr_job_use_case = submit_ocr_job_use_case

    async def execute(self, request: UploadDocumentRequest) -> DocumentSummary:
        async with self._uow:
            existing_versions = await self._uow.documents.list_versions_for_title(
                request.title, tenant_id=request.tenant_id
            )
            next_version = max(d.version for d in existing_versions) + 1 if existing_versions else 1

            document = Document(
                tenant_id=request.tenant_id,
                title=request.title,
                subject=request.subject,
                grade_level=request.grade_level,
                version=next_version,
                created_by=request.actor_id,
            )
            await self._uow.documents.add(document)

            current_latest = next(
                (d for d in existing_versions if d.superseded_by_document_id is None), None
            )
            if current_latest is not None:
                current_latest.mark_superseded(by_document_id=document.id)
                await self._uow.documents.save(current_latest)

            await self._uow.commit()

        ocr_job = await self._submit_ocr_job_use_case.execute(
            SubmitOCRJobRequest(
                actor_id=request.actor_id,
                tenant_id=request.tenant_id,
                file_content=request.file_content,
                file_name=request.file_name,
                declared_content_type=request.declared_content_type,
                hint_subject=request.subject,
            )
        )
        document.source_ocr_job_id = ocr_job.id
        async with self._uow:
            await self._uow.documents.save(document)
            await self._uow.commit()

        return to_document_summary(document)
