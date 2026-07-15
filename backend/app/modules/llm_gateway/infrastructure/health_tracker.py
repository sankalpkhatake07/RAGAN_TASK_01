"""Provider Health Monitoring — an in-process rolling-latency tracker
`ProviderRouter`'s latency-based routing strategy reads from. Mirrors
`app.infrastructure.resilience.circuit_breaker.CircuitBreaker`'s
in-process, per-key, not-Redis-backed scope choice for the identical
reason: this instance's own recent latency history is what should
govern *this* instance's routing decisions.
"""

from collections import deque
from dataclasses import dataclass, field

_MAX_SAMPLES = 20
_UNKNOWN_PROVIDER_LATENCY_MS = 5000.0
"""A provider this instance has never called successfully sorts behind
every provider with a proven track record under latency-based routing,
but not infinitely behind — it can still win if every proven provider
is even slower."""


@dataclass
class _ProviderStats:
    latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=_MAX_SAMPLES))


class ProviderHealthTracker:
    def __init__(self) -> None:
        self._stats: dict[str, _ProviderStats] = {}

    def record_latency(self, provider: str, latency_ms: float) -> None:
        self._stats.setdefault(provider, _ProviderStats()).latencies_ms.append(latency_ms)

    def p50_latency_ms(self, provider: str) -> float:
        stats = self._stats.get(provider)
        if not stats or not stats.latencies_ms:
            return _UNKNOWN_PROVIDER_LATENCY_MS
        ordered = sorted(stats.latencies_ms)
        return ordered[len(ordered) // 2]
