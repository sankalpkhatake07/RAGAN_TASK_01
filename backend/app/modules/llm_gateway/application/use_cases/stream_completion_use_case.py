"""Streaming Manager's application-layer half (design explanation §4):
drives `LLMProviderPort.stream()` with fallback applied only to the
*initial* connection attempt — once a chunk has been yielded to the
caller, no further fallback or retry happens for that request. Not a
`UseCase[RequestT, ResponseT]` (mirrors `ProcessOCRJobUseCase`'s
reasoning: this is a streaming generator, not a single request/response
operation).
"""

import time
from collections.abc import AsyncIterator, Callable
from decimal import Decimal

from app.core.config import Settings
from app.domain.audit_log_entry import AuditLogEntry
from app.modules.ai_platform.application.dtos import ResolvedModel
from app.modules.llm_gateway.application.dtos import GenerateCompletionRequest
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.domain.entities import LLMRequestLog
from app.modules.llm_gateway.domain.enums import LLMProviderName, RequestStatus
from app.modules.llm_gateway.domain.exceptions import AllProvidersUnavailableError
from app.modules.llm_gateway.domain.ports.provider import LLMProviderPort
from app.modules.llm_gateway.domain.value_objects import LLMGenerationRequest, LLMStreamChunk
from app.modules.llm_gateway.infrastructure.unit_of_work import LLMGatewayUnitOfWork

BuildProvider = Callable[[LLMProviderName, Settings], LLMProviderPort]


class StreamCompletionUseCase:
    def __init__(
        self,
        uow: LLMGatewayUnitOfWork,
        router: ProviderRouter,
        build_provider: BuildProvider,
        settings: Settings,
        *,
        max_fallback_attempts: int,
    ) -> None:
        self._uow = uow
        self._router = router
        self._build_provider = build_provider
        self._settings = settings
        self._max_fallback_attempts = max_fallback_attempts

    async def execute(self, request: GenerateCompletionRequest) -> AsyncIterator[LLMStreamChunk]:
        candidates = await self._router.rank_candidates(
            capability_tag=request.capability_tag,
            strategy=request.routing_strategy,
            manual_model_version_id=request.manual_model_version_id,
        )

        errors: list[str] = []
        start = time.monotonic()

        for candidate in candidates[: self._max_fallback_attempts]:
            provider = self._build_provider(LLMProviderName(candidate.provider), self._settings)
            gen_request = LLMGenerationRequest(
                messages=request.messages,
                model=candidate.version_label,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                response_format=request.response_format,
                tools=request.tools,
            )
            stream_iter = provider.stream(gen_request)
            try:
                first_chunk = await anext(stream_iter)
            except StopAsyncIteration:
                first_chunk = None
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{candidate.provider}: {exc}")
                continue

            # Connected successfully — commit to this provider. No more
            # fallback past this point, even if the rest of the stream
            # fails (design explanation §4: retrying a partially-consumed
            # stream would duplicate tokens the caller already has).
            accumulated = ""
            final_usage_tokens = 0
            if first_chunk is not None:
                accumulated += first_chunk.delta_text
                yield first_chunk
            async for chunk in stream_iter:
                accumulated += chunk.delta_text
                if chunk.usage is not None:
                    final_usage_tokens = chunk.usage.total_tokens
                yield chunk

            latency_ms = int((time.monotonic() - start) * 1000)
            await self._record_success(request, candidate, final_usage_tokens, latency_ms)
            return

        raise AllProvidersUnavailableError(
            f"All {len(candidates)} candidate(s) failed to connect: {'; '.join(errors)}"
        )

    async def _record_success(
        self,
        request: GenerateCompletionRequest,
        candidate: ResolvedModel,
        total_tokens: int,
        latency_ms: int,
    ) -> None:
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
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=total_tokens,
                tokens_estimated=True,
                cost_usd=cost_usd,
                latency_ms=latency_ms,
                status=RequestStatus.SUCCESS,
            )
            await self._uow.request_logs.add(log)
            await self._uow.audit_logs.add(
                AuditLogEntry(
                    tenant_id=request.tenant_id,
                    actor_id=request.actor_id,
                    action="llm_gateway.stream_completed",
                    target_type="llm_request_log",
                    target_id=log.id,
                )
            )
            await self._uow.commit()
