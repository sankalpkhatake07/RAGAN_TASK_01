"""Unit tests for `node_factory.build_node` — the retry + timeout +
circuit-breaker wrapper every raw node function is registered through.

The wrapped node never re-raises: retry exhaustion, a timeout, and an
open circuit all return a partial state update recording the failure in
`errors`, never propagate an exception (that's what lets the graph's
conditional edges route around a degraded dependency instead of
crashing).
"""

import asyncio

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker
from app.modules.workflow.domain.state import WorkflowState
from app.modules.workflow.infrastructure.node_factory import build_node


def _breaker(*, threshold: int = 5, cooldown: int = 60) -> CircuitBreaker:
    return CircuitBreaker(failure_threshold=threshold, cooldown_seconds=cooldown)


async def test_success_path_returns_raw_result_and_records_breaker_success() -> None:
    calls: list[WorkflowState] = []

    async def raw_fn(state: WorkflowState) -> dict[str, object]:
        calls.append(state)
        return {"question": "normalized"}

    breaker = _breaker()
    wrapped = build_node(
        "question_received", raw_fn, circuit_breaker=breaker, max_retries=3, timeout_seconds=1.0
    )

    result = await wrapped({"question": "raw"})

    assert result == {"question": "normalized"}
    assert len(calls) == 1
    assert breaker.is_open("question_received") is False


async def test_retry_then_succeed_returns_success_result() -> None:
    attempts = {"count": 0}

    async def raw_fn(state: WorkflowState) -> dict[str, object]:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise RuntimeError("transient failure")
        return {"expanded_query": "ok"}

    wrapped = build_node(
        "query_expansion",
        raw_fn,
        circuit_breaker=_breaker(),
        max_retries=3,
        timeout_seconds=1.0,
        backoff_base_seconds=0.001,
    )

    result = await wrapped({})

    assert result == {"expanded_query": "ok"}
    assert attempts["count"] == 2


async def test_retry_exhaustion_returns_error_update_instead_of_raising() -> None:
    async def raw_fn(state: WorkflowState) -> dict[str, object]:
        raise RuntimeError("always fails")

    wrapped = build_node(
        "hybrid_retrieval",
        raw_fn,
        circuit_breaker=_breaker(threshold=10),
        max_retries=2,
        timeout_seconds=1.0,
        backoff_base_seconds=0.001,
    )

    result = await wrapped({"errors": []})

    assert result["errors"] == [{"node": "hybrid_retrieval", "message": "always fails"}]


async def test_retry_exhaustion_preserves_existing_errors_in_state() -> None:
    async def raw_fn(state: WorkflowState) -> dict[str, object]:
        raise RuntimeError("second failure")

    wrapped = build_node(
        "llm_router",
        raw_fn,
        circuit_breaker=_breaker(threshold=10),
        max_retries=1,
        timeout_seconds=1.0,
    )

    existing_error = {"node": "hybrid_retrieval", "message": "prior failure"}
    result = await wrapped({"errors": [existing_error]})

    assert result["errors"] == [
        existing_error,
        {"node": "llm_router", "message": "second failure"},
    ]


async def test_circuit_open_short_circuits_without_calling_raw_fn() -> None:
    calls: list[WorkflowState] = []

    async def raw_fn(state: WorkflowState) -> dict[str, object]:
        calls.append(state)
        return {}

    breaker = _breaker(threshold=1, cooldown=9999)
    breaker.record_failure("hybrid_retrieval")
    assert breaker.is_open("hybrid_retrieval") is True

    wrapped = build_node(
        "hybrid_retrieval", raw_fn, circuit_breaker=breaker, max_retries=3, timeout_seconds=1.0
    )

    result = await wrapped({"errors": []})

    assert calls == []
    assert result["errors"] == [{"node": "hybrid_retrieval", "message": "circuit breaker open"}]


async def test_timeout_triggers_error_update_via_slow_raw_fn() -> None:
    async def slow_raw_fn(state: WorkflowState) -> dict[str, object]:
        await asyncio.sleep(1.0)
        return {}

    wrapped = build_node(
        "hybrid_retrieval",
        slow_raw_fn,
        circuit_breaker=_breaker(threshold=10),
        max_retries=1,
        timeout_seconds=0.01,
    )

    result = await wrapped({"errors": []})

    assert result["errors"] == [{"node": "hybrid_retrieval", "message": "timed out after 0.01s"}]


async def test_max_retries_bounds_the_number_of_attempts() -> None:
    attempts = {"count": 0}

    async def raw_fn(state: WorkflowState) -> dict[str, object]:
        attempts["count"] += 1
        raise RuntimeError("nope")

    wrapped = build_node(
        "re_ranking",
        raw_fn,
        circuit_breaker=_breaker(threshold=10),
        max_retries=4,
        timeout_seconds=1.0,
        backoff_base_seconds=0.001,
    )

    await wrapped({"errors": []})

    assert attempts["count"] == 4
