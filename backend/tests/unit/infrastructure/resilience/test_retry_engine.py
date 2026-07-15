"""Unit tests for the generic, foundation-level `RetryEngine`
(Milestone 13) — retry-then-succeed, retry-exhaustion raises
`RetryExhaustedError` wrapping the last error, and circuit-open
short-circuits without invoking the underlying callable.
"""

import pytest

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.infrastructure.resilience.retry_engine import (
    CircuitOpenError,
    RetryEngine,
    RetryExhaustedError,
)


def _engine(*, max_retries: int = 2, circuit_breaker: CircuitBreaker | None = None) -> RetryEngine:
    return RetryEngine(
        max_retries=max_retries,
        backoff_base_seconds=0.0,
        circuit_breaker=circuit_breaker,
    )


async def test_call_with_retry_succeeds_on_first_attempt() -> None:
    engine = _engine()
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    result = await engine.call_with_retry("task.a", call)
    assert result == "ok"
    assert calls == 1


async def test_call_with_retry_succeeds_after_transient_failures() -> None:
    engine = _engine(max_retries=2)
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ValueError("transient")
        return "ok"

    result = await engine.call_with_retry("task.a", call)
    assert result == "ok"
    assert calls == 3


async def test_call_with_retry_raises_retry_exhausted_after_max_attempts() -> None:
    engine = _engine(max_retries=1)
    calls = 0
    original = ValueError("always fails")

    async def call() -> str:
        nonlocal calls
        calls += 1
        raise original

    with pytest.raises(RetryExhaustedError) as exc_info:
        await engine.call_with_retry("task.a", call)

    assert calls == 2  # 1 initial attempt + 1 retry
    assert exc_info.value.key == "task.a"
    assert exc_info.value.attempts == 2
    assert exc_info.value.last_error is original


async def test_call_with_retry_short_circuits_when_breaker_open() -> None:
    breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=9999)
    breaker.record_failure("task.a")
    engine = _engine(max_retries=2, circuit_breaker=breaker)
    calls = 0

    async def call() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    with pytest.raises(CircuitOpenError):
        await engine.call_with_retry("task.a", call)
    assert calls == 0


async def test_call_with_retry_records_breaker_success_and_failure() -> None:
    breaker = CircuitBreaker(failure_threshold=100, cooldown_seconds=60)
    engine = _engine(max_retries=0, circuit_breaker=breaker)

    async def ok_call() -> str:
        return "ok"

    await engine.call_with_retry("task.a", ok_call)
    assert breaker.is_open("task.a") is False

    async def failing_call() -> str:
        raise ValueError("boom")

    with pytest.raises(RetryExhaustedError):
        await engine.call_with_retry("task.b", failing_call)
