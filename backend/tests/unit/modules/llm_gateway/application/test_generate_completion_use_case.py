"""Unit tests for `GenerateCompletionUseCase` — success, fallback on
failure, cache hit, and all-providers-unavailable, against fakes."""

from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import uuid4

import pytest

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.ai_platform.application.dtos import ResolvedModel
from app.modules.llm_gateway.application.dtos import GenerateCompletionRequest
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.application.use_cases.generate_completion_use_case import (
    GenerateCompletionUseCase,
)
from app.modules.llm_gateway.domain.enums import LLMProviderName, MessageRole, RequestStatus
from app.modules.llm_gateway.domain.exceptions import (
    AllProvidersUnavailableError,
    ProviderRequestFailedError,
)
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    LLMMessage,
    LLMStreamChunk,
    TokenUsage,
)
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker
from app.modules.llm_gateway.infrastructure.retry_engine import RetryEngine

from .fakes import FakeLLMGatewayUnitOfWork


class _FakeProvider:
    def __init__(self, provider: LLMProviderName, *, fails: bool = False) -> None:
        self.provider = provider
        self._fails = fails
        self.call_count = 0

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:  # noqa: ARG002
        self.call_count += 1
        if self._fails:
            raise ProviderRequestFailedError("simulated failure")
        return LLMGenerationResponse(
            content="hello world",
            finish_reason="stop",
            usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )

    def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:  # noqa: ARG002
        raise NotImplementedError


class _FakeCache:
    def __init__(self) -> None:
        self.store: dict[str, LLMGenerationResponse] = {}

    async def get(self, cache_key: str) -> LLMGenerationResponse | None:
        return self.store.get(cache_key)

    async def set(self, cache_key: str, response: LLMGenerationResponse) -> None:
        self.store[cache_key] = response


class _FakeListActiveModels:
    def __init__(self, candidates: list[ResolvedModel]) -> None:
        self._candidates = candidates

    async def execute(self, request) -> list[ResolvedModel]:  # noqa: ARG002
        return self._candidates


def _resolved(provider: LLMProviderName, model_version_id=None) -> ResolvedModel:
    return ResolvedModel(
        model_id=uuid4(),
        model_version_id=model_version_id or uuid4(),
        name=f"{provider.value}-model",
        provider=provider.value,
        version_label="v1",
        cost_per_1k_tokens=Decimal("0.01"),
    )


def _request(*, temperature: float = 0.7) -> GenerateCompletionRequest:
    return GenerateCompletionRequest(
        actor_id=uuid4(),
        tenant_id=None,
        messages=(LLMMessage(role=MessageRole.USER, content="hi"),),
        temperature=temperature,
    )


def _build_use_case(
    candidates: list[ResolvedModel],
    providers: dict[LLMProviderName, _FakeProvider],
    *,
    cache: _FakeCache | None = None,
) -> tuple[GenerateCompletionUseCase, FakeLLMGatewayUnitOfWork]:
    uow = FakeLLMGatewayUnitOfWork()
    router = ProviderRouter(
        _FakeListActiveModels(candidates), ProviderHealthTracker(), priority_order=[]
    )
    retry_engine = RetryEngine(
        circuit_breaker=CircuitBreaker(failure_threshold=100, cooldown_seconds=60),
        health_tracker=ProviderHealthTracker(),
        max_retries=1,
        backoff_base_seconds=0.0,
    )

    def build_provider(provider_name: LLMProviderName, settings) -> _FakeProvider:  # noqa: ARG001
        return providers[provider_name]

    from app.core.config import get_settings

    use_case = GenerateCompletionUseCase(
        uow,
        router,
        retry_engine,
        cache or _FakeCache(),
        build_provider,
        get_settings(),
        max_fallback_attempts=3,
    )
    return use_case, uow


async def test_generate_completion_succeeds_on_first_candidate() -> None:
    candidate = _resolved(LLMProviderName.OPENAI)
    provider = _FakeProvider(LLMProviderName.OPENAI)
    use_case, uow = _build_use_case([candidate], {LLMProviderName.OPENAI: provider})

    result = await use_case.execute(_request())

    assert result.content == "hello world"
    assert result.provider == "openai"
    assert result.fallback_count == 0
    assert result.cache_hit is False
    assert uow.committed is True
    assert len(uow.request_logs.by_id) == 1


async def test_generate_completion_falls_back_to_second_candidate() -> None:
    openai_candidate = _resolved(LLMProviderName.OPENAI)
    anthropic_candidate = _resolved(LLMProviderName.ANTHROPIC)
    failing_provider = _FakeProvider(LLMProviderName.OPENAI, fails=True)
    working_provider = _FakeProvider(LLMProviderName.ANTHROPIC)
    use_case, _ = _build_use_case(
        [openai_candidate, anthropic_candidate],
        {LLMProviderName.OPENAI: failing_provider, LLMProviderName.ANTHROPIC: working_provider},
    )

    result = await use_case.execute(_request())

    assert result.provider == "anthropic"
    assert result.fallback_count == 1


async def test_generate_completion_raises_when_every_candidate_fails() -> None:
    candidate = _resolved(LLMProviderName.OPENAI)
    provider = _FakeProvider(LLMProviderName.OPENAI, fails=True)
    use_case, uow = _build_use_case([candidate], {LLMProviderName.OPENAI: provider})

    with pytest.raises(AllProvidersUnavailableError):
        await use_case.execute(_request())

    logged = list(uow.request_logs.by_id.values())
    assert len(logged) == 1
    assert logged[0].status == RequestStatus.ERROR


async def test_generate_completion_cache_hit_skips_provider_call() -> None:
    candidate = _resolved(LLMProviderName.OPENAI)
    provider = _FakeProvider(LLMProviderName.OPENAI)
    cache = _FakeCache()
    use_case, _ = _build_use_case([candidate], {LLMProviderName.OPENAI: provider}, cache=cache)

    first = await use_case.execute(_request(temperature=0.0))
    assert provider.call_count == 1
    assert first.cache_hit is False

    second = await use_case.execute(_request(temperature=0.0))
    assert provider.call_count == 1  # not called again
    assert second.cache_hit is True
    assert second.content == "hello world"


async def test_generate_completion_not_cached_at_nonzero_temperature() -> None:
    candidate = _resolved(LLMProviderName.OPENAI)
    provider = _FakeProvider(LLMProviderName.OPENAI)
    use_case, _ = _build_use_case([candidate], {LLMProviderName.OPENAI: provider})

    await use_case.execute(_request(temperature=0.7))
    await use_case.execute(_request(temperature=0.7))
    assert provider.call_count == 2
