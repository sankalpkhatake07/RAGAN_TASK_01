"""Unit tests for `StreamCompletionUseCase` — fallback only applies to
the initial connection attempt, never mid-stream."""

from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.ai_platform.application.dtos import ResolvedModel
from app.modules.llm_gateway.application.dtos import GenerateCompletionRequest
from app.modules.llm_gateway.application.router import ProviderRouter
from app.modules.llm_gateway.application.use_cases.stream_completion_use_case import (
    StreamCompletionUseCase,
)
from app.modules.llm_gateway.domain.enums import LLMProviderName, MessageRole
from app.modules.llm_gateway.domain.exceptions import AllProvidersUnavailableError
from app.modules.llm_gateway.domain.value_objects import (
    LLMGenerationRequest,
    LLMMessage,
    LLMStreamChunk,
    TokenUsage,
)
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker

from .fakes import FakeLLMGatewayUnitOfWork


class _FailsToConnectProvider:
    provider = LLMProviderName.OPENAI

    async def generate(self, request):  # noqa: ARG002
        raise NotImplementedError

    async def stream(self, request) -> AsyncIterator[LLMStreamChunk]:  # noqa: ARG002
        raise ConnectionError("cannot connect")
        yield  # pragma: no cover - makes this an async generator


class _WorksProvider:
    provider = LLMProviderName.ANTHROPIC

    async def generate(self, request):  # noqa: ARG002
        raise NotImplementedError

    async def stream(self, request: LLMGenerationRequest) -> AsyncIterator[LLMStreamChunk]:  # noqa: ARG002
        yield LLMStreamChunk(delta_text="hel", is_final=False)
        yield LLMStreamChunk(delta_text="lo", is_final=False)
        yield LLMStreamChunk(
            delta_text="",
            is_final=True,
            finish_reason="stop",
            usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
        )


class _FakeListActiveModels:
    def __init__(self, candidates: list[ResolvedModel]) -> None:
        self._candidates = candidates

    async def execute(self, request) -> list[ResolvedModel]:  # noqa: ARG002
        return self._candidates


def _resolved(provider: LLMProviderName) -> ResolvedModel:
    return ResolvedModel(
        model_id=uuid4(),
        model_version_id=uuid4(),
        name=f"{provider.value}-model",
        provider=provider.value,
        version_label="v1",
        cost_per_1k_tokens=Decimal("0.01"),
    )


def _request() -> GenerateCompletionRequest:
    return GenerateCompletionRequest(
        actor_id=uuid4(),
        tenant_id=None,
        messages=(LLMMessage(role=MessageRole.USER, content="hi"),),
    )


async def test_stream_falls_back_to_next_candidate_on_connect_failure() -> None:
    uow = FakeLLMGatewayUnitOfWork()
    candidates = [_resolved(LLMProviderName.OPENAI), _resolved(LLMProviderName.ANTHROPIC)]
    providers = {
        LLMProviderName.OPENAI: _FailsToConnectProvider(),
        LLMProviderName.ANTHROPIC: _WorksProvider(),
    }
    router = ProviderRouter(
        _FakeListActiveModels(candidates), ProviderHealthTracker(), priority_order=[]
    )

    from app.core.config import get_settings

    use_case = StreamCompletionUseCase(
        uow,
        router,
        lambda name, settings: providers[name],  # noqa: ARG005
        get_settings(),
        max_fallback_attempts=3,
    )

    chunks = [chunk async for chunk in use_case.execute(_request())]
    assert "".join(c.delta_text for c in chunks) == "hello"
    assert chunks[-1].is_final is True
    assert uow.committed is True


async def test_stream_raises_when_every_candidate_fails_to_connect() -> None:
    uow = FakeLLMGatewayUnitOfWork()
    candidates = [_resolved(LLMProviderName.OPENAI)]
    router = ProviderRouter(
        _FakeListActiveModels(candidates), ProviderHealthTracker(), priority_order=[]
    )

    from app.core.config import get_settings

    use_case = StreamCompletionUseCase(
        uow,
        router,
        lambda name, settings: _FailsToConnectProvider(),  # noqa: ARG005
        get_settings(),
        max_fallback_attempts=3,
    )

    with pytest.raises(AllProvidersUnavailableError):
        async for _ in use_case.execute(_request()):
            pass
