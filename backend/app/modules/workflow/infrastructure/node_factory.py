"""Node Factory + Retry Engine + Timeout Manager (design explanation §2,
§5, §6) — wraps a raw node function with bounded retry, a timeout, a
circuit breaker, and metrics/trace instrumentation before it's ever
registered with the graph. Node implementations themselves stay pure
`WorkflowState -> dict` functions with zero retry/timeout logic inline.

The wrapped node **never re-raises** — after every retry is exhausted
(or the circuit is open), it returns a partial state update recording
the failure in `state["errors"]`, so the graph keeps running and
conditional edges decide how to route around the failure (design
explanation's Fallback strategy). This is what makes a single degraded
dependency a `DEGRADED` execution, not a crashed one.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

from app.core.logging import get_logger
from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.metrics import (
    WORKFLOW_NODE_DURATION_SECONDS,
    WORKFLOW_NODE_EXECUTIONS_TOTAL,
)

logger = get_logger(__name__)

RawNodeFn = Callable[[WorkflowState], Awaitable[dict[str, object]]]
NodeFn = Callable[[WorkflowState], Awaitable[dict[str, object]]]


def build_node(
    node_name: str,
    raw_fn: RawNodeFn,
    *,
    circuit_breaker: CircuitBreaker,
    max_retries: int,
    timeout_seconds: float,
    backoff_base_seconds: float = 0.1,
) -> NodeFn:
    async def wrapped(state: WorkflowState) -> dict[str, object]:
        if circuit_breaker.is_open(node_name):
            WORKFLOW_NODE_EXECUTIONS_TOTAL.labels(node_name=node_name, outcome="circuit_open").inc()
            return _error_update(state, node_name, "circuit breaker open")

        last_error: str = "unknown error"
        for attempt in range(1, max_retries + 1):
            start = time.monotonic()
            try:
                result = await asyncio.wait_for(raw_fn(state), timeout=timeout_seconds)
            except TimeoutError:
                last_error = f"timed out after {timeout_seconds}s"
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
            else:
                latency = time.monotonic() - start
                WORKFLOW_NODE_DURATION_SECONDS.labels(
                    node_name=node_name, outcome="success"
                ).observe(latency)
                WORKFLOW_NODE_EXECUTIONS_TOTAL.labels(node_name=node_name, outcome="success").inc()
                circuit_breaker.record_success(node_name)
                return result

            latency = time.monotonic() - start
            WORKFLOW_NODE_DURATION_SECONDS.labels(node_name=node_name, outcome="retry").observe(
                latency
            )
            circuit_breaker.record_failure(node_name)
            logger.warning(
                "workflow_node_attempt_failed",
                node_name=node_name,
                attempt=attempt,
                max_retries=max_retries,
                error=last_error,
            )
            if attempt < max_retries:
                await asyncio.sleep(backoff_base_seconds * (2 ** (attempt - 1)))

        WORKFLOW_NODE_EXECUTIONS_TOTAL.labels(node_name=node_name, outcome="failure").inc()
        return _error_update(state, node_name, last_error)

    return wrapped


def _error_update(state: WorkflowState, node_name: str, message: str) -> dict[str, object]:
    existing_errors = state.get("errors", [])
    return {
        "errors": [*existing_errors, {"node": node_name, "message": message}],
    }
