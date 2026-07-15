"""A lightweight, in-process, per-key circuit breaker.

Relocated to the foundation layer in Milestone 9: `app.modules.workflow`
(Milestone 8) was its first consumer and originally owned it as a
module-private class; `app.modules.llm_gateway` (Milestone 9) is a
second, independent consumer needing the identical mechanism keyed by
provider name instead of node name — the same "second real consumer
promotes a class to the foundation" pattern already used for
`audit_logs` (Milestone 3). Behavior-preserving: identical logic, only
the owning module changed.

In-process, not Redis-backed — a deliberate scope choice: this
instance's own recent failure history is what should govern whether
*this* instance keeps hammering a dependency; cross-instance
breaker-state sharing would need a Redis-backed implementation, a real
future upgrade behind this same interface, not built speculatively now.
"""

import time
from dataclasses import dataclass


@dataclass
class _BreakerState:
    consecutive_failures: int = 0
    opened_at: float | None = None


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int, cooldown_seconds: int) -> None:
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._states: dict[str, _BreakerState] = {}

    def _state_for(self, key: str) -> _BreakerState:
        return self._states.setdefault(key, _BreakerState())

    def is_open(self, key: str) -> bool:
        state = self._state_for(key)
        if state.opened_at is None:
            return False
        if time.monotonic() - state.opened_at >= self._cooldown_seconds:
            # Cooldown elapsed — half-open: allow the next attempt through,
            # which will re-close the breaker on success or re-open it on
            # failure via record_failure/record_success below.
            state.opened_at = None
            state.consecutive_failures = 0
            return False
        return True

    def record_success(self, key: str) -> None:
        state = self._state_for(key)
        state.consecutive_failures = 0
        state.opened_at = None

    def record_failure(self, key: str) -> None:
        state = self._state_for(key)
        state.consecutive_failures += 1
        if state.consecutive_failures >= self._failure_threshold:
            state.opened_at = time.monotonic()
