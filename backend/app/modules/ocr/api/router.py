"""OCR API routes (`API_SPEC.md` §3).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here. Auth reuses
Identity's `get_current_principal`/`AccessTokenClaims`
(CODING_STANDARDS.md §3: a shared, API-layer-only primitive).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import CurrentPrincipalDep
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission
from app.modules.ocr.api.dependencies import (
    get_cancel_use_case,
    get_get_use_case,
    get_list_use_case,
    get_retry_use_case,
    get_submit_use_case,
)
from app.modules.ocr.api.schemas import (
    OCRJobDetailResponseSchema,
    OCRJobResponseSchema,
    OCRRegionResponseSchema,
)
from app.modules.ocr.application.dtos import (
    CancelOCRJobRequest,
    GetOCRJobRequest,
    ListOCRJobsRequest,
    OCRJobDetail,
    OCRJobSummary,
    RetryOCRJobRequest,
    SubmitOCRJobRequest,
)
from app.modules.ocr.application.use_cases.cancel_use_case import CancelOCRJobUseCase
from app.modules.ocr.application.use_cases.get_use_case import GetOCRJobUseCase
from app.modules.ocr.application.use_cases.list_use_case import ListOCRJobsUseCase
from app.modules.ocr.application.use_cases.retry_use_case import RetryOCRJobUseCase
from app.modules.ocr.application.use_cases.submit_use_case import SubmitOCRJobUseCase

router = APIRouter(prefix="/ocr", tags=["ocr"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_job_schema(summary: OCRJobSummary) -> OCRJobResponseSchema:
    return OCRJobResponseSchema(
        id=summary.id,
        status=summary.status,
        source_file_type=summary.source_file_type,
        source_file_size_bytes=summary.source_file_size_bytes,
        hint_subject=summary.hint_subject,
        overall_confidence=summary.overall_confidence,
        language_detected=summary.language_detected,
        engine_used=summary.engine_used,
        warnings=summary.warnings,
        retry_count=summary.retry_count,
        pages_total=summary.pages_total,
        pages_completed=summary.pages_completed,
        is_cancelled=summary.is_cancelled,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        completed_at=summary.completed_at,
    )


def _to_detail_schema(detail: OCRJobDetail) -> OCRJobDetailResponseSchema:
    return OCRJobDetailResponseSchema(
        job=_to_job_schema(detail.job),
        full_text=detail.full_text,
        regions=[
            OCRRegionResponseSchema(
                id=region.id,
                page_number=region.page_number,
                region_type=region.region_type,
                text=region.text,
                bounding_box=region.bounding_box,
                confidence=region.confidence,
                reading_order=region.reading_order,
                engine_used=region.engine_used,
            )
            for region in detail.regions
        ],
    )


async def _enforce_ocr_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"ocr-submit:{principal.user_id}",
        max_requests=container.settings.ocr_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "OCR submission rate limit exceeded", retry_after_seconds=result.reset_after_seconds
        )


def _can_view_any(principal: AccessTokenClaims) -> bool:
    return Permission.OCR_JOBS_VIEW_ANY in principal.permissions


@router.post(
    "/jobs",
    response_model=ResponseEnvelope[OCRJobResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_enforce_ocr_rate_limit)],
)
async def submit_ocr_job(
    principal: CurrentPrincipalDep,
    use_case: Annotated[SubmitOCRJobUseCase, Depends(get_submit_use_case)],
    file: Annotated[UploadFile, File()],
    hint_subject: Annotated[str | None, Form()] = None,
) -> ResponseEnvelope[OCRJobResponseSchema]:
    file_content = await file.read()
    result = await use_case.execute(
        SubmitOCRJobRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            file_content=file_content,
            file_name=file.filename or "upload",
            declared_content_type=file.content_type or "application/octet-stream",
            hint_subject=hint_subject,
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())


@router.get("/jobs/{job_id}", response_model=ResponseEnvelope[OCRJobDetailResponseSchema])
async def get_ocr_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetOCRJobUseCase, Depends(get_get_use_case)],
) -> ResponseEnvelope[OCRJobDetailResponseSchema]:
    result = await use_case.execute(
        GetOCRJobRequest(
            job_id=job_id,
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
        )
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


@router.get("/jobs", response_model=ResponseEnvelope[list[OCRJobResponseSchema]])
async def list_ocr_jobs(
    principal: CurrentPrincipalDep,
    use_case: Annotated[ListOCRJobsUseCase, Depends(get_list_use_case)],
    status_filter: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: UUID | None = None,
) -> ResponseEnvelope[list[OCRJobResponseSchema]]:
    results = await use_case.execute(
        ListOCRJobsRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
            status=status_filter,
            limit=limit,
            cursor=cursor,
        )
    )
    return ResponseEnvelope(data=[_to_job_schema(r) for r in results], meta=_meta())


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_ocr_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[CancelOCRJobUseCase, Depends(get_cancel_use_case)],
) -> None:
    await use_case.execute(
        CancelOCRJobRequest(
            job_id=job_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )


@router.post("/jobs/{job_id}/retry", response_model=ResponseEnvelope[OCRJobResponseSchema])
async def retry_ocr_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[RetryOCRJobUseCase, Depends(get_retry_use_case)],
) -> ResponseEnvelope[OCRJobResponseSchema]:
    result = await use_case.execute(
        RetryOCRJobRequest(job_id=job_id, actor_id=principal.user_id, tenant_id=principal.tenant_id)
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())
