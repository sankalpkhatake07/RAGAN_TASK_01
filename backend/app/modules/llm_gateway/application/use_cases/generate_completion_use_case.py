"""The Multi-LLM Gateway's core operation: route -> (cache) -> call with
retry -> fall back to the next candidate on failure -> record Cost
Tracking/Token Accounting/Latency Tracking -> return. This is the one
use case every future caller (a future Answer Generation milestone,
`workflow.llm_router`'s eventual real invocation) depends on — nothing
above this module ever imports a provider SDK (`Goal`).
"""

import functools
import time
from collections.abc import Callable
from decimal import Decimal

from app.application.use_case import UseCase
from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.dtos import ResolvedModel
from app.modules.llm_gateway.application.dtos import CompletionResult, GenerateCompletionRequest
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.domain.constants import CACHEABLE_TEMPERATURE
from app.modules.llm_gateway.domain.entities import LLMRequestLog
from app.modules.llm_gateway.domain.enums import LLMProviderName, RequestStatus
from app.modules.llm_gateway.domain.exceptions import (
    AllProvidersUnavailableError,
    ProviderCircuitOpenError,
    ProviderRequestFailedError,
)
from app.modules.llm_gateway.domain.ports.provider import LLMProviderPort
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
)
from app.modules.llm_gateway.infrastructure.metrics import (
    LLM_CACHE_TOTAL,
    LLM_REQUEST_DURATION_SECONDS,
    LLM_REQUESTS_TOTAL,
    LLM_TOKENS_TOTAL,
)
from app.modules.llm_gateway.infrastructure.response_cache import LLMResponseCache, hash_request
from app.modules.llm_gateway.infrastructure.retry_engine import RetryEngine
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork

BuildProvider = Callable[[LLMProviderName, Settings], LLMProviderPort]


class GenerateCompletionUseCase(UseCase[GenerateCompletionRequest, CompletionResult]):
    def __init__(
        self,
        uow: LLMGatewayUnitOfWork,
        router: ProviderRouter,
        retry_engine: RetryEngine,
        cache: LLMResponseCache,
        build_provider: BuildProvider,
        settings: Settings,
        *,
        max_fallback_attempts: int,
    ) -> None:
        self._uow = uow
        self._router = router
        self._retry_engine = retry_engine
        self._cache = cache
        self._build_provider = build_provider
        self._settings = settings
        self._max_fallback_attempts = max_fallback_attempts

    async def execute(self, request: GenerateCompletionRequest) -> CompletionResult:
        candidates = await self._router.rank_candidates(
            capability_tag=request.capability_tag,
            strategy=request.routing_strategy,
            manual_model_version_id=request.manual_model_version_id,
        )

        cacheable = request.temperature == CACHEABLE_TEMPERATURE
        errors: list[str] = []
        start = time.monotonic()

        for fallback_count, candidate in enumerate(candidates[: self._max_fallback_attempts]):
            gen_request = LLMGenerationRequest(
                messages=request.messages,
                model=candidate.version_label,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                response_format=request.response_format,
                tools=request.tools,
            )
            cache_key = (
                hash_request(str(candidate.model_version_id), gen_request) if cacheable else None
            )

            if cache_key is not None:
                cached = await self._cache.get(cache_key)
                if cached is not None:
                    LLM_CACHE_TOTAL.labels(outcome="hit").inc()
                    latency_ms = int((time.monotonic() - start) * 1000)
                    return await self._record(
                        request,
                        candidate,
                        content=cached.content,
                        finish_reason=cached.finish_reason,
                        prompt_tokens=cached.usage.prompt_tokens,
                        completion_tokens=cached.usage.completion_tokens,
                        total_tokens=cached.usage.total_tokens,
                        latency_ms=latency_ms,
                        cache_hit=True,
                        fallback_count=fallback_count,
                        status=RequestStatus.SUCCESS,
                    )
                LLM_CACHE_TOTAL.labels(outcome="miss").inc()

            provider = self._build_provider(LLMProviderName(candidate.provider), self._settings)
            call = functools.partial(provider.generate, gen_request)
            try:
                response = await self._retry_engine.call_with_retry(candidate.provider, call)
            except (ProviderRequestFailedError, ProviderCircuitOpenError) as exc:
                errors.append(f"{candidate.provider}: {exc}")
                LLM_REQUESTS_TOTAL.labels(provider=candidate.provider, outcome="error").inc()
                continue

            latency_ms = int((time.monotonic() - start) * 1000)
            LLM_REQUEST_DURATION_SECONDS.labels(
                provider=candidate.provider, outcome="success"
            ).observe(latency_ms / 1000)
            LLM_REQUESTS_TOTAL.labels(provider=candidate.provider, outcome="success").inc()
            LLM_TOKENS_TOTAL.labels(provider=candidate.provider, token_type="prompt").inc(
                response.usage.prompt_tokens
            )
            LLM_TOKENS_TOTAL.labels(provider=candidate.provider, token_type="completion").inc(
                response.usage.completion_tokens
            )

            if cache_key is not None:
                await self._cache.set(cache_key, response)

            return await self._record(
                request,
                candidate,
                content=response.content,
                finish_reason=response.finish_reason,
                prompt_tokens=response.usage.prompt_tokens,
                completion_tokens=response.usage.completion_tokens,
                total_tokens=response.usage.total_tokens,
                latency_ms=latency_ms,
                cache_hit=False,
                fallback_count=fallback_count,
                status=(
                    RequestStatus.SUCCESS if fallback_count == 0 else RequestStatus.FALLBACK_SUCCESS
                ),
                tokens_estimated=response.usage.estimated,
            )

        latency_ms = int((time.monotonic() - start) * 1000)
        async with self._uow:
            await self._uow.request_logs.add(
                LLMRequestLog(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    provider="none",
                    model="none",
                    prompt_version_id=request.prompt_version_id,
                    answer_id=request.answer_id,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    cost_usd=Decimal("0"),
                    latency_ms=latency_ms,
                    status=RequestStatus.ERROR,
                    fallback_count=len(candidates),
                    error_message="; ".join(errors),
                )
            )
            await self._uow.commit()
        raise AllProvidersUnavailableError(
            f"All {len(candidates)} candidate(s) failed: {'; '.join(errors)}"
        )

    async def _record(
        self,
        request: GenerateCompletionRequest,
        candidate: ResolvedModel,
        *,
        content: str,
        finish_reason: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        latency_ms: int,
        cache_hit: bool,
        fallback_count: int,
        status: RequestStatus,
        tokens_estimated: bool = False,
    ) -> CompletionResult:
        cost_usd = (Decimal(total_tokens) / Decimal(1000)) * candidate.cost_per_1k_tokens

        async with self._uow:
            log = LLMRequestLog(
                tenant_id=request.tenant_id,
                actor_id=request.actor_id,
                provider=candidate.provider,
                model=candidate.version_label,
                model_version_id=candidate.model_version_id,
                prompt_version_id=request.prompt_version_id,
                answer_id=request.answer_id,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                tokens_estimated=tokens_estimated,
                cost_usd=cost_usd,
                latency_ms=latency_ms,
                status=status,
                cache_hit=cache_hit,
                fallback_count=fallback_count,
            )
            await self._uow.request_logs.add(log)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action="llm_gateway.generation_completed",
                    target_type="llm_request_log",
                    target_id=log.id,
                )
            )
            await self._uow.commit()

        return CompletionResult(
            request_log_id=log.id,
            provider=candidate.provider,
            model=candidate.version_label,
            model_version_id=candidate.model_version_id,
            content=content,
            finish_reason=finish_reason,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            cache_hit=cache_hit,
            fallback_count=fallback_count,
        )
