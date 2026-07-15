"""Knowledge Base Admin API — Document Upload, Document Versioning
(`API_SPEC.md` §5, Milestone 12)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission
from app.modules.knowledge_base.api.dependencies import (
    get_get_document_use_case,
    get_list_documents_use_case,
    get_upload_document_use_case,
)
from app.modules.knowledge_base.api.schemas import DocumentResponseSchema
from app.modules.knowledge_base.application.dtos import (
    DocumentSummary,
    GetDocumentRequest,
    ListDocumentsRequest,
    UploadDocumentRequest,
)
from app.modules.knowledge_base.application.use_cases.get_document_use_case import (
    GetDocumentUseCase,
)
from app.modules.knowledge_base.application.use_cases.list_documents_use_case import (
    ListDocumentsUseCase,
)
from app.modules.knowledge_base.application.use_cases.upload_document_use_case import (
    UploadDocumentUseCase,
)

router = APIRouter(prefix="/admin/documents", tags=["knowledge-base-admin"])

_ManagerPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.KNOWLEDGE_BASE_MANAGE))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_schema(summary: DocumentSummary) -> DocumentResponseSchema:
    return DocumentResponseSchema(
        id=summary.id,
        title=summary.title,
        subject=summary.subject,
        grade_level=summary.grade_level,
        version=summary.version,
        status=summary.status.value,
        source_ocr_job_id=summary.source_ocr_job_id,
        processing_job_id=summary.processing_job_id,
        superseded_by_document_id=summary.superseded_by_document_id,
        created_at=summary.created_at,
    )


@router.post(
    "",
    response_model=ResponseEnvelope[DocumentResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[UploadDocumentUseCase, Depends(get_upload_document_use_case)],
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()],
    subject: Annotated[str | None, Form()] = None,
    grade_level: Annotated[str | None, Form()] = None,
) -> ResponseEnvelope[DocumentResponseSchema]:
    file_content = await file.read()
    result = await use_case.execute(
        UploadDocumentRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            title=title,
            subject=subject,
            grade_level=grade_level,
            file_content=file_content,
            file_name=file.filename or "upload",
            declared_content_type=file.content_type or "application/octet-stream",
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())


@router.get("", response_model=ResponseEnvelope[list[DocumentResponseSchema]])
async def list_documents(
    principal: _ManagerPrincipalDep,
    use_case: Annotated[ListDocumentsUseCase, Depends(get_list_documents_use_case)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ResponseEnvelope[list[DocumentResponseSchema]]:
    results = await use_case.execute(
        ListDocumentsRequest(tenant_id=principal.tenant_id, limit=limit, offset=offset)
    )
    return ResponseEnvelope(data=[_to_schema(r) for r in results], meta=_meta())


@router.get("/{document_id}", response_model=ResponseEnvelope[DocumentResponseSchema])
async def get_document(
    document_id: UUID,
    principal: _ManagerPrincipalDep,
    use_case: Annotated[GetDocumentUseCase, Depends(get_get_document_use_case)],
) -> ResponseEnvelope[DocumentResponseSchema]:
    result = await use_case.execute(
        GetDocumentRequest(
            document_id=document_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )
    return ResponseEnvelope(data=_to_schema(result), meta=_meta())
