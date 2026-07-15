"""Chunking API routes (design explanation §5-§6).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here. Auth reuses
Identity's `get_current_principal`/`AccessTokenClaims`
(CODING_STANDARDS.md §3: a shared, API-layer-only primitive).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.chunking.api.dependencies import (
    get_cancel_use_case,
    get_get_use_case,
    get_list_use_case,
    get_retry_use_case,
    get_submit_use_case,
)
from app.modules.chunking.api.schemas import (
    ChunkMetadataResponseSchema,
    ChunkResponseSchema,
    ProcessingJobDetailResponseSchema,
    ProcessingJobResponseSchema,
    SubmitProcessingJobRequestSchema,
)
from app.modules.chunking.application.dtos import (
    CancelProcessingJobRequest,
    GetProcessingJobRequest,
    ListProcessingJobsRequest,
    ProcessingJobDetail,
    ProcessingJobSummary,
    RetryProcessingJobRequest,
    SubmitProcessingJobRequest,
)
from app.modules.chunking.application.use_cases.cancel_use_case import CancelProcessingJobUseCase
from app.modules.chunking.application.use_cases.get_use_case import GetProcessingJobUseCase
from app.modules.chunking.application.use_cases.list_use_case import ListProcessingJobsUseCase
from app.modules.chunking.application.use_cases.retry_use_case import RetryProcessingJobUseCase
from app.modules.chunking.application.use_cases.submit_use_case import SubmitProcessingJobUseCase
from app.modules.identity.api.dependencies import CurrentPrincipalDep
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/chunking", tags=["chunking"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_job_schema(summary: ProcessingJobSummary) -> ProcessingJobResponseSchema:
    return ProcessingJobResponseSchema(
        id=summary.id,
        ocr_job_id=summary.ocr_job_id,
        document_id=summary.document_id,
        status=summary.status,
        chunking_strategy=summary.chunking_strategy,
        retry_count=summary.retry_count,
        error_message=summary.error_message,
        chunks_created=summary.chunks_created,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        completed_at=summary.completed_at,
    )


def _to_detail_schema(detail: ProcessingJobDetail) -> ProcessingJobDetailResponseSchema:
    return ProcessingJobDetailResponseSchema(
        job=_to_job_schema(detail.job),
        chunks=[
            ChunkResponseSchema(
                id=chunk.id,
                parent_chunk_id=chunk.parent_chunk_id,
                sequence_number=chunk.sequence_number,
                document_sequence=chunk.document_sequence,
                content=chunk.content,
                content_hash=chunk.content_hash,
                estimated_tokens=chunk.estimated_tokens,
                estimated_words=chunk.estimated_words,
                estimated_characters=chunk.estimated_characters,
                metadata=(
                    ChunkMetadataResponseSchema(
                        subject=chunk.metadata.subject,
                        chapter=chunk.metadata.chapter,
                        topic=chunk.metadata.topic,
                        section=chunk.metadata.section,
                        heading_level=chunk.metadata.heading_level,
                        page_start=chunk.metadata.page_start,
                        page_end=chunk.metadata.page_end,
                        chunk_type=chunk.metadata.chunk_type,
                        language=chunk.metadata.language,
                        difficulty=chunk.metadata.difficulty,
                        curriculum=chunk.metadata.curriculum,
                        board=chunk.metadata.board,
                        grade=chunk.metadata.grade,
                        source=chunk.metadata.source,
                        version=chunk.metadata.version,
                        processing_version=chunk.metadata.processing_version,
                        source_engine=chunk.metadata.source_engine,
                        processing_timestamp=chunk.metadata.processing_timestamp,
                    )
                    if chunk.metadata
                    else None
                ),
            )
            for chunk in detail.chunks
        ],
    )


async def _enforce_chunking_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"chunking-submit:{principal.user_id}",
        max_requests=container.settings.chunking_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "Chunking submission rate limit exceeded",
            retry_after_seconds=result.reset_after_seconds,
        )


def _can_view_any(principal: AccessTokenClaims) -> bool:
    return Permission.CHUNKING_JOBS_VIEW_ANY in principal.permissions


@router.post(
    "/jobs",
    response_model=ResponseEnvelope[ProcessingJobResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_enforce_chunking_rate_limit)],
)
async def submit_processing_job(
    body: SubmitProcessingJobRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[SubmitProcessingJobUseCase, Depends(get_submit_use_case)],
) -> ResponseEnvelope[ProcessingJobResponseSchema]:
    result = await use_case.execute(
        SubmitProcessingJobRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            ocr_job_id=body.ocr_job_id,
            document_id=body.document_id,
            chunking_strategy=body.chunking_strategy,
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())


@router.get("/jobs/{job_id}", response_model=ResponseEnvelope[ProcessingJobDetailResponseSchema])
async def get_processing_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetProcessingJobUseCase, Depends(get_get_use_case)],
) -> ResponseEnvelope[ProcessingJobDetailResponseSchema]:
    result = await use_case.execute(
        GetProcessingJobRequest(
            job_id=job_id,
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
        )
    )
    return ResponseEnvelope(data=_to_detail_schema(result), meta=_meta())


@router.get("/jobs", response_model=ResponseEnvelope[list[ProcessingJobResponseSchema]])
async def list_processing_jobs(
    principal: CurrentPrincipalDep,
    use_case: Annotated[ListProcessingJobsUseCase, Depends(get_list_use_case)],
    status_filter: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: UUID | None = None,
) -> ResponseEnvelope[list[ProcessingJobResponseSchema]]:
    results = await use_case.execute(
        ListProcessingJobsRequest(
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
async def cancel_processing_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[CancelProcessingJobUseCase, Depends(get_cancel_use_case)],
) -> None:
    await use_case.execute(
        CancelProcessingJobRequest(
            job_id=job_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )


@router.post("/jobs/{job_id}/retry", response_model=ResponseEnvelope[ProcessingJobResponseSchema])
async def retry_processing_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[RetryProcessingJobUseCase, Depends(get_retry_use_case)],
) -> ResponseEnvelope[ProcessingJobResponseSchema]:
    result = await use_case.execute(
        RetryProcessingJobRequest(
            job_id=job_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())
