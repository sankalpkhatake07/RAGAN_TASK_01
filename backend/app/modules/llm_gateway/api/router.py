"""LLM Gateway API routes.

Every handler: parse request via DTO, call exactly one application use
case, map the result to a response DTO — no business logic here.
`/generate/stream` is the one exception to "call exactly one use case":
it drives an async generator directly into a `StreamingResponse`,
mirroring `ARCHITECTURE.md` §7a's SSE consumption path.
"""

import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.api.schemas.envelope import ResponseEnvelope, ResponseMeta
from app.core.container import Container
from app.domain.exceptions import RateLimitedError
from app.domain.value_objects import CorrelationId
from app.modules.identity.api.dependencies import CurrentPrincipalDep, require_permission
from app.modules.identity.domain.ports.security import AccessTokenClaims
from app.modules.identity.domain.services.permissions import Permission
from app.modules.llm_gateway.api.dependencies import (
    get_generate_completion_use_case,
    get_list_request_logs_use_case,
    get_stream_completion_use_case,
    get_usage_stats_use_case,
)
from app.modules.llm_gateway.api.schemas import (
    CompletionResultSchema,
    GenerateCompletionRequestSchema,
    RequestLogSummarySchema,
    UsageStatsResponseSchema,
)
from app.modules.llm_gateway.application.dtos import (
    GenerateCompletionRequest,
    ListRequestLogsRequest,
    UsageStatsRequest,
)
from app.modules.llm_gateway.application.use_cases.generate_completion_use_case import (
    GenerateCompletionUseCase,
)
from app.modules.llm_gateway.application.use_cases.get_usage_stats_use_case import (
    GetUsageStatsUseCase,
)
from app.modules.llm_gateway.application.use_cases.list_request_logs_use_case import (
    ListRequestLogsUseCase,
)
from app.modules.llm_gateway.application.use_cases.stream_completion_use_case import (
    StreamCompletionUseCase,
)
from app.modules.llm_gateway.domain.value_objects import LLMMessage, ToolDefinition

router = APIRouter(prefix="/llm-gateway", tags=["llm-gateway"])

ViewAnyPrincipalDep = Annotated[
    AccessTokenClaims, Depends(require_permission(Permission.LLM_GATEWAY_VIEW_ANY))
]


def _meta() -> ResponseMeta:
    correlation_id = CorrelationId.new()
    return ResponseMeta(correlation_id=str(correlation_id), request_id=str(correlation_id))


def _to_domain_request(
    body: GenerateCompletionRequestSchema, principal: AccessTokenClaims
) -> GenerateCompletionRequest:
    return GenerateCompletionRequest(
        actor_id=principal.user_id,
        tenant_id=principal.tenant_id,
        messages=tuple(LLMMessage(role=m.role, content=m.content) for m in body.messages),
        capability_tag=body.capability_tag,
        routing_strategy=body.routing_strategy,
        manual_model_version_id=body.manual_model_version_id,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        response_format=body.response_format,
        tools=tuple(
            ToolDefinition(name=t.name, description=t.description, parameters=t.parameters)
            for t in body.tools
        ),
        prompt_version_id=body.prompt_version_id,
    )


async def _enforce_llm_gateway_rate_limit(request: Request, principal: CurrentPrincipalDep) -> None:
    container: Container = request.app.state.container
    result = await container.rate_limiter.check(
        f"llm-gateway-generate:{principal.user_id}",
        max_requests=container.settings.llm_gateway_rate_limit_per_user_per_minute,
        window_seconds=60,
    )
    if not result.allowed:
        raise RateLimitedError(
            "LLM Gateway rate limit exceeded", retry_after_seconds=result.reset_after_seconds
        )


@router.post(
    "/generate",
    response_model=ResponseEnvelope[CompletionResultSchema],
    dependencies=[Depends(_enforce_llm_gateway_rate_limit)],
)
async def generate(
    body: GenerateCompletionRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[GenerateCompletionUseCase, Depends(get_generate_completion_use_case)],
) -> ResponseEnvelope[CompletionResultSchema]:
    result = await use_case.execute(_to_domain_request(body, principal))
    return ResponseEnvelope(
        data=CompletionResultSchema(
            request_log_id=result.request_log_id,
            provider=result.provider,
            model=result.model,
            model_version_id=result.model_version_id,
            content=result.content,
            finish_reason=result.finish_reason,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            cost_usd=result.cost_usd,
            latency_ms=result.latency_ms,
            cache_hit=result.cache_hit,
            fallback_count=result.fallback_count,
        ),
        meta=_meta(),
    )


@router.post(
    "/generate/stream",
    dependencies=[Depends(_enforce_llm_gateway_rate_limit)],
)
async def generate_stream(
    body: GenerateCompletionRequestSchema,
    principal: CurrentPrincipalDep,
    use_case: Annotated[StreamCompletionUseCase, Depends(get_stream_completion_use_case)],
) -> StreamingResponse:
    domain_request = _to_domain_request(body, principal)

    async def _event_stream() -> AsyncIterator[bytes]:
        async for chunk in use_case.execute(domain_request):
            payload = {
                "delta_text": chunk.delta_text,
                "is_final": chunk.is_final,
                "finish_reason": chunk.finish_reason,
            }
            yield f"data: {json.dumps(payload)}\n\n".encode()

    return StreamingResponse(_event_stream(), media_type="text/event-stream")


@router.get("/requests", response_model=ResponseEnvelope[list[RequestLogSummarySchema]])
async def list_requests(
    principal: ViewAnyPrincipalDep,
    use_case: Annotated[ListRequestLogsUseCase, Depends(get_list_request_logs_use_case)],
    limit: int = Query(default=20, ge=1, le=100),
    cursor: UUID | None = None,
) -> ResponseEnvelope[list[RequestLogSummarySchema]]:
    results = await use_case.execute(
        ListRequestLogsRequest(tenant_id=principal.tenant_id, limit=limit, cursor=cursor)
    )
    return ResponseEnvelope(
        data=[
            RequestLogSummarySchema(
                id=r.id,
                provider=r.provider,
                model=r.model,
                status=r.status,
                total_tokens=r.total_tokens,
                cost_usd=r.cost_usd,
                latency_ms=r.latency_ms,
                cache_hit=r.cache_hit,
                fallback_count=r.fallback_count,
                created_at=r.created_at,
            )
            for r in results
        ],
        meta=_meta(),
    )


@router.get("/stats", response_model=ResponseEnvelope[UsageStatsResponseSchema])
async def usage_stats(
    principal: ViewAnyPrincipalDep,
    use_case: Annotated[GetUsageStatsUseCase, Depends(get_usage_stats_use_case)],
    since_hours: int = 24,
) -> ResponseEnvelope[UsageStatsResponseSchema]:
    result = await use_case.execute(
        UsageStatsRequest(tenant_id=principal.tenant_id, since_hours=since_hours)
    )
    return ResponseEnvelope(
        data=UsageStatsResponseSchema(
            total_requests=result.total_requests,
            cache_hit_count=result.cache_hit_count,
            cache_hit_rate=result.cache_hit_rate,
            fallback_count=result.fallback_count,
            error_count=result.error_count,
            total_tokens=result.total_tokens,
            total_cost_usd=result.total_cost_usd,
            average_latency_ms=result.average_latency_ms,
        ),
        meta=_meta(),
    )
