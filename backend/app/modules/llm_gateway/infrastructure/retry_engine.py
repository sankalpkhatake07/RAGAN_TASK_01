"""Retry Engine — wraps a single provider call with bounded exponential
backoff plus a circuit-breaker check, keyed by provider name. Mirrors
`app.modules.workflow.infrastructure.node_factory`'s retry-loop shape,
generalized here to wrap an arbitrary awaitable rather than a graph
node specifically.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.llm_gateway.domain.exceptions import (
    ProviderCircuitOpenError,
    ProviderRequestFailedError,
)
from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker


class RetryEngine:
    def __init__(
        self,
        *,
        circuit_breaker: CircuitBreaker,
        health_tracker: ProviderHealthTracker,
        max_retries: int,
        backoff_base_seconds: float = 0.1,
    ) -> None:
        self._circuit_breaker = circuit_breaker
        self._health_tracker = health_tracker
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds

    async def call_with_retry[T](self, provider: str, call: Callable[[], Awaitable[T]]) -> T:
        if self._circuit_breaker.is_open(provider):
            raise ProviderCircuitOpenError(f"Circuit open for provider {provider!r}")

        last_error: ProviderRequestFailedError | None = None
        for attempt in range(1, self._max_retries + 2):
            start = time.monotonic()
            try:
                result = await call()
            except ProviderRequestFailedError as exc:
                last_error = exc
                self._circuit_breaker.record_failure(provider)
                if attempt <= self._max_retries:
                    await asyncio.sleep(self._backoff_base_seconds * (2 ** (attempt - 1)))
                continue
            else:
                self._health_tracker.record_latency(provider, (time.monotonic() - start) * 1000)
                self._circuit_breaker.record_success(provider)
                return result

        assert last_error is not None  # noqa: S101 — loop always sets it before falling through
        raise last_error
