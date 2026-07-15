"""Retrieval API routes (design explanation — REST APIs).

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO (CODING_STANDARDS.md §13) — no
business logic, no direct repository/adapter access here.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import CurrentPrincipalDep
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission
from app.modules.retrieval.api.dependencies import (
    get_debug_retrieval_use_case,
    get_retrieve_context_use_case,
    get_search_statistics_use_case,
    get_search_use_case,
)
from app.modules.retrieval.api.schemas import (
    ContextBlockSchema,
    DebugRetrievalResponseSchema,
    RetrieveContextRequestSchema,
    RetrieveContextResponseSchema,
    SearchFiltersSchema,
    SearchRequestSchema,
    SearchResponseSchema,
    SearchResultItemSchema,
    SearchStatisticsResponseSchema,
)
from app.modules.retrieval.application.dtos import (
    DebugRetrievalRequest,
    RetrieveContextRequest,
    SearchFiltersRequest,
    SearchRequest,
    SearchStatisticsRequest,
)
from app.modules.retrieval.application.use_cases.debug_retrieval_use_case import (
    DebugRetrievalUseCase,
)
from app.modules.retrieval.application.use_cases.retrieve_context_use_case import (
    RetrieveContextUseCase,
)
from app.modules.retrieval.application.use_cases.search_statistics_use_case import (
    SearchStatisticsUseCase,
)
from app.modules.retrieval.application.use_cases.search_use_case import SearchUseCase

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_filters(schema: SearchFiltersSchema) -> SearchFiltersRequest:
    return SearchFiltersRequest(
        subject=schema.subject,
        chapter=schema.chapter,
        topic=schema.topic,
        grade=schema.grade,
        language=schema.language,
        processing_job_id=schema.processing_job_id,
        version=schema.version,
    )


async def _enforce_retrieval_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"retrieval-search:{principal.user_id}",
        max_requests=container.settings.retrieval_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "Retrieval rate limit exceeded", retry_after_seconds=result.reset_after_seconds
        )


def _can_view_any(principal: AccessTokenClaims) -> bool:
    return Permission.RETRIEVAL_DEBUG_VIEW_ANY in principal.permissions


@router.post(
    "/search",
    response_model=ResponseEnvelope[SearchResponseSchema],
    dependencies=[Depends(_enforce_retrieval_rate_limit)],
)
async def search(
    body: SearchRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[SearchUseCase, Depends(get_search_use_case)],
) -> ResponseEnvelope[SearchResponseSchema]:
    result = await use_case.execute(
        SearchRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            query_text=body.query_text,
            filters=_to_filters(body.filters),
            top_k=body.top_k,
        )
    )
    return ResponseEnvelope(
        data=SearchResponseSchema(
            search_query_id=result.search_query_id,
            results=[
                SearchResultItemSchema(
                    chunk_id=r.chunk_id,
                    processing_job_id=r.processing_job_id,
                    content=r.content,
                    score=r.score,
                    chunk_type=r.chunk_type,
                    chapter=r.chapter,
                    section=r.section,
                )
                for r in result.results
            ],
            confidence_score=result.confidence_score,
            cache_hit=result.cache_hit,
            latency_ms=result.latency_ms,
        ),
        meta=_meta(),
    )


@router.post(
    "/context",
    response_model=ResponseEnvelope[RetrieveContextResponseSchema],
    dependencies=[Depends(_enforce_retrieval_rate_limit)],
)
async def retrieve_context(
    body: RetrieveContextRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[RetrieveContextUseCase, Depends(get_retrieve_context_use_case)],
) -> ResponseEnvelope[RetrieveContextResponseSchema]:
    result = await use_case.execute(
        RetrieveContextRequest(
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            query_text=body.query_text,
            filters=_to_filters(body.filters),
            top_k=body.top_k,
            token_budget=body.token_budget,
        )
    )
    return ResponseEnvelope(
        data=RetrieveContextResponseSchema(
            search_query_id=result.search_query_id,
            blocks=[
                ContextBlockSchema(
                    content=b.content,
                    chunk_ids=b.chunk_ids,
                    score=b.score,
                    chunk_type=b.chunk_type,
                    chapter=b.chapter,
                    section=b.section,
                )
                for b in result.blocks
            ],
            confidence_score=result.confidence_score,
            total_estimated_tokens=result.total_estimated_tokens,
            cache_hit=result.cache_hit,
            latency_ms=result.latency_ms,
        ),
        meta=_meta(),
    )


@router.get(
    "/debug/{search_query_id}", response_model=ResponseEnvelope[DebugRetrievalResponseSchema]
)
async def debug_retrieval(
    search_query_id: UUID,
    principal: CurrentPrincipalDep,
    use_case: Annotated[DebugRetrievalUseCase, Depends(get_debug_retrieval_use_case)],
) -> ResponseEnvelope[DebugRetrievalResponseSchema]:
    result = await use_case.execute(
        DebugRetrievalRequest(
            search_query_id=search_query_id,
            actor_id=principal.user_id,
            tenant_id=principal.tenant_id,
            can_view_any=_can_view_any(principal),
        )
    )
    return ResponseEnvelope(
        data=DebugRetrievalResponseSchema(
            search_query_id=result.search_query_id,
            query_text=result.query_text,
            filters=result.filters,
            top_k=result.top_k,
            embedding_version_id=result.embedding_version_id,
            dense_result_count=result.dense_result_count,
            sparse_result_count=result.sparse_result_count,
            fused_result_count=result.fused_result_count,
            final_result_count=result.final_result_count,
            confidence_score=result.confidence_score,
            cache_hit=result.cache_hit,
            latency_ms=result.latency_ms,
            result_chunk_ids=result.result_chunk_ids,
        ),
        meta=_meta(),
    )


@router.get("/stats", response_model=ResponseEnvelope[SearchStatisticsResponseSchema])
async def search_statistics(
    principal: CurrentPrincipalDep,
    use_case: Annotated[SearchStatisticsUseCase, Depends(get_search_statistics_use_case)],
    since_hours: int = 24,
) -> ResponseEnvelope[SearchStatisticsResponseSchema]:
    result = await use_case.execute(
        SearchStatisticsRequest(tenant_id=principal.tenant_id, since_hours=since_hours)
    )
    return ResponseEnvelope(
        data=SearchStatisticsResponseSchema(
            total_searches=result.total_searches,
            cache_hit_count=result.cache_hit_count,
            cache_hit_rate=result.cache_hit_rate,
            average_latency_ms=result.average_latency_ms,
            average_confidence_score=result.average_confidence_score,
        ),
        meta=_meta(),
    )
