"""Embedding API routes (design explanation §5-§6).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.embedding.api.dependencies import (
    get_cancel_use_case,
    get_collection_stats_use_case,
    get_delete_embeddings_use_case,
    get_get_use_case,
    get_list_use_case,
    get_reindex_use_case,
    get_retry_use_case,
    get_submit_use_case,
)
from app.modules.embedding.api.schemas import (
    CollectionStatsResponseSchema,
    DeleteEmbeddingsRequestSchema,
    DeleteEmbeddingsResponseSchema,
    EmbeddingJobResponseSchema,
    ReindexRequestSchema,
    SubmitEmbeddingJobRequestSchema,
)
from app.modules.embedding.application.dtos import (
    CancelEmbeddingJobRequest,
    CollectionStatsRequest,
    DeleteEmbeddingsRequest,
    EmbeddingJobSummary,
    GetEmbeddingJobRequest,
    ListEmbeddingJobsRequest,
    ReindexRequest,
    RetryEmbeddingJobRequest,
    SubmitEmbeddingJobRequest,
)
from app.modules.embedding.application.use_cases.cancel_use_case import CancelEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.collection_stats_use_case import (
    CollectionStatsUseCase,
)
from app.modules.embedding.application.use_cases.delete_embeddings_use_case import (
    DeleteEmbeddingsUseCase,
)
from app.modules.embedding.application.use_cases.get_use_case import GetEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.list_use_case import ListEmbeddingJobsUseCase
from app.modules.embedding.application.use_cases.reindex_use_case import ReindexUseCase
from app.modules.embedding.application.use_cases.retry_use_case import RetryEmbeddingJobUseCase
from app.modules.embedding.application.use_cases.submit_use_case import SubmitEmbeddingJobUseCase
from app.modules.identity.api.dependencies import CurrentPrincipalDep
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission

router = APIRouter(prefix="/embeddings", tags=["embeddings"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_job_schema(summary: EmbeddingJobSummary) -> EmbeddingJobResponseSchema:
    return EmbeddingJobResponseSchema(
        id=summary.id,
        processing_job_id=summary.processing_job_id,
        embedding_version_id=summary.embedding_version_id,
        status=summary.status,
        total_chunks=summary.total_chunks,
        embedded_count=summary.embedded_count,
        skipped_count=summary.skipped_count,
        retry_count=summary.retry_count,
        error_message=summary.error_message,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        completed_at=summary.completed_at,
    )


async def _enforce_embedding_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"embedding-submit:{principal.user_id}",
        max_requests=container.settings.embedding_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "Embedding submission rate limit exceeded",
            retry_after_seconds=result.reset_after_seconds,
        )


def _can_view_any(principal: AccessTokenClaims) -> bool:
    return Permission.EMBEDDING_JOBS_VIEW_ANY in principal.permissions


@router.post(
    "/jobs",
    response_model=ResponseEnvelope[EmbeddingJobResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_enforce_embedding_rate_limit)],
)
async def submit_embedding_job(
    body: SubmitEmbeddingJobRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[SubmitEmbeddingJobUseCase, Depends(get_submit_use_case)],
) -> ResponseEnvelope[EmbeddingJobResponseSchema]:
    result = await use_case.execute(
        SubmitEmbeddingJobRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            processing_job_id=body.processing_job_id,
            embedding_version_id=body.embedding_version_id,
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())


@router.get("/jobs/{job_id}", response_model=ResponseEnvelope[EmbeddingJobResponseSchema])
async def get_embedding_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GetEmbeddingJobUseCase, Depends(get_get_use_case)],
) -> ResponseEnvelope[EmbeddingJobResponseSchema]:
    result = await use_case.execute(
        GetEmbeddingJobRequest(
            job_id=job_id,
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())


@router.get("/jobs", response_model=ResponseEnvelope[list[EmbeddingJobResponseSchema]])
async def list_embedding_jobs(
    principal: CurrentPrincipalDep,
    use_case: Annotated[ListEmbeddingJobsUseCase, Depends(get_list_use_case)],
    status_filter: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    cursor: UUID | None = None,
) -> ResponseEnvelope[list[EmbeddingJobResponseSchema]]:
    results = await use_case.execute(
        ListEmbeddingJobsRequest(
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
async def cancel_embedding_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[CancelEmbeddingJobUseCase, Depends(get_cancel_use_case)],
) -> None:
    await use_case.execute(
        CancelEmbeddingJobRequest(
            job_id=job_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )


@router.post("/jobs/{job_id}/retry", response_model=ResponseEnvelope[EmbeddingJobResponseSchema])
async def retry_embedding_job(
    job_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[RetryEmbeddingJobUseCase, Depends(get_retry_use_case)],
) -> ResponseEnvelope[EmbeddingJobResponseSchema]:
    result = await use_case.execute(
        RetryEmbeddingJobRequest(
            job_id=job_id, actor_id=principal.user_id, tenant_id=principal.tenant_id
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())


@router.post(
    "/reindex",
    response_model=ResponseEnvelope[EmbeddingJobResponseSchema],
    status_code=status.HTTP_202_ACCEPTED,
)
async def reindex(
    body: ReindexRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[ReindexUseCase, Depends(get_reindex_use_case)],
) -> ResponseEnvelope[EmbeddingJobResponseSchema]:
    result = await use_case.execute(
        ReindexRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            processing_job_id=body.processing_job_id,
            embedding_version_id=body.embedding_version_id,
        )
    )
    return ResponseEnvelope(data=_to_job_schema(result), meta=_meta())


@router.post("/delete", response_model=ResponseEnvelope[DeleteEmbeddingsResponseSchema])
async def delete_embeddings(
    body: DeleteEmbeddingsRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[DeleteEmbeddingsUseCase, Depends(get_delete_embeddings_use_case)],
) -> ResponseEnvelope[DeleteEmbeddingsResponseSchema]:
    result = await use_case.execute(
        DeleteEmbeddingsRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            processing_job_id=body.processing_job_id,
        )
    )
    return ResponseEnvelope(
        data=DeleteEmbeddingsResponseSchema(deleted_count=result.deleted_count), meta=_meta()
    )


@router.get("/collections/stats", response_model=ResponseEnvelope[CollectionStatsResponseSchema])
async def collection_stats(
    principal: CurrentPrincipalDep,
    use_case: Annotated[CollectionStatsUseCase, Depends(get_collection_stats_use_case)],
    embedding_version_id: UUID | None = None,
) -> ResponseEnvelope[CollectionStatsResponseSchema]:
    result = await use_case.execute(
        CollectionStatsRequest(embedding_version_id=embedding_version_id)
    )
    return ResponseEnvelope(
        data=CollectionStatsResponseSchema(
            embedding_version_id=result.embedding_version_id,
            collection_name=result.collection_name,
            provider=result.provider,
            model_name=result.model_name,
            dimension=result.dimension,
            points_count=result.points_count,
            vectors_count=result.vectors_count,
            status=result.status,
        ),
        meta=_meta(),
    )
