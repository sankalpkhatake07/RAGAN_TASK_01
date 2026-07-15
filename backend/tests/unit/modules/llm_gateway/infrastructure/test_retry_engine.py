"""Unit tests for `RetryEngine` — retry-then-succeed, retry-exhaustion
re-raises, circuit-open short-circuits without calling the underlying
callable."""

import pytest

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.llm_gateway.domain.exceptions import (
    ProviderCircuitOpenError,
    ProviderRequestFailedError,
)
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker
from app.modules.llm_gateway.infrastructure.retry_engine import RetryEngine


def _engine(*, max_retries: int = 2) -> RetryEngine:
    return RetryEngine(
        circuit_breaker=CircuitBreaker(failure_threshold=100, cooldown_seconds=60),
        health_tracker=ProviderHealthTracker(),
        max_retries=max_retries,
        backoff_base_seconds=0.0,
    )


async def test_call_with_retry_succeeds_on_first_attempt() -> None:
    engine = _engine()
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    result = await engine.call_with_retry("openai", call)
    assert result == "ok"
    assert calls == 1


async def test_call_with_retry_succeeds_after_transient_failures() -> None:
    engine = _engine(max_retries=2)
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ProviderRequestFailedError("transient")
        return "ok"

    result = await engine.call_with_retry("openai", call)
    assert result == "ok"
    assert calls == 3


async def test_call_with_retry_raises_after_exhausting_retries() -> None:
    engine = _engine(max_retries=1)
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        raise ProviderRequestFailedError("always fails")

    with pytest.raises(ProviderRequestFailedError):
        await engine.call_with_retry("openai", call)
    assert calls == 2  # 1 initial attempt + 1 retry


async def test_call_with_retry_short_circuits_when_breaker_open() -> None:
    breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=9999)
    breaker.record_failure("openai")
    engine = RetryEngine(
        circuit_breaker=breaker, health_tracker=ProviderHealthTracker(), max_retries=2
    )
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    with pytest.raises(ProviderCircuitOpenError):
        await engine.call_with_retry("openai", call)
    assert calls == 0


async def test_call_with_retry_records_success_latency() -> None:
    tracker = ProviderHealthTracker()
    engine = RetryEngine(
        circuit_breaker=CircuitBreaker(failure_threshold=100, cooldown_seconds=60),
        health_tracker=tracker,
        max_retries=1,
    )

    async def call() -> str:
        return "ok"

    await engine.call_with_retry("openai", call)
    assert tracker.p50_latency_ms("openai") < 5000.0
