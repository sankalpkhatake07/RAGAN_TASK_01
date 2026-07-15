"""A generic, foundation-level Retry Engine — bounded exponential
backoff plus an optional per-key `CircuitBreaker` check, wrapping an
arbitrary awaitable.

Promoted to the foundation layer in Milestone 13: `app.modules.
llm_gateway.infrastructure.retry_engine.RetryEngine` (Milestone 9) was
the first real consumer, specialized to `ProviderRequestFailedError`/
`ProviderCircuitOpenError`; `app.infrastructure.queue.celery_task_runner`
(Milestone 13) is a second, independent consumer needing the identical
bounded-backoff mechanism for arbitrary background-task exceptions — the
same "second real consumer promotes a class to the foundation" pattern
already used for `audit_logs` (Milestone 3) and `CircuitBreaker` itself
(Milestone 9). `llm_gateway`'s own `RetryEngine` is left as-is,
unmigrated — its provider-specific exception typing and health-tracker
integration are real, module-specific behavior a generic engine
shouldn't dilute; retrofitting it purely for architectural symmetry
would violate "frozen means frozen."
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker


class RetryExhaustedError(Exception):
    """Raised when every retry attempt failed; wraps the last exception."""

    def __init__(self, key: str, attempts: int, last_error: Exception) -> None:
        self.key = key
        self.attempts = attempts
        self.last_error = last_error
        super().__init__(f"{key!r} failed after {attempts} attempt(s): {last_error}")


class CircuitOpenError(Exception):
    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"Circuit open for {key!r}")


class RetryEngine:
    def __init__(
        self,
        *,
        max_retries: int,
        backoff_base_seconds: float = 0.5,
        retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
        circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds
        self._retryable_exceptions = retryable_exceptions
        self._circuit_breaker = circuit_breaker

    async def call_with_retry[T](self, key: str, call: Callable[[], Awaitable[T]]) -> T:
        if self._circuit_breaker is not None and self._circuit_breaker.is_open(key):
            raise CircuitOpenError(key)

        last_error: Exception | None = None
        for attempt in range(1, self._max_retries + 2):
            start = time.monotonic()
            try:
                result = await call()
            except self._retryable_exceptions as exc:
                last_error = exc
                if self._circuit_breaker is not None:
                    self._circuit_breaker.record_failure(key)
                if attempt <= self._max_retries:
                    await asyncio.sleep(self._backoff_base_seconds * (2 ** (attempt - 1)))
                continue
            else:
                if self._circuit_breaker is not None:
                    self._circuit_breaker.record_success(key)
                _ = time.monotonic() - start  # latency observed by the caller, not this engine
                return result

        assert last_error is not None  # noqa: S101 — loop always sets it before falling through
        raise RetryExhaustedError(key, self._max_retries + 1, last_error)
