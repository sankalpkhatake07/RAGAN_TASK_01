"""Unit tests for `CircuitBreaker` — closed -> open -> half-open -> closed
transitions. Cooldown elapsing is verified deterministically by patching
`time.monotonic` rather than sleeping in the test."""

from unittest.mock import patch

from app.infrastructure.resilience.circuit_breaker import CircuitBreaker


def test_breaker_starts_closed() -> None:
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=60)

    assert breaker.is_open("hybrid_retrieval") is False


def test_breaker_opens_after_reaching_failure_threshold() -> None:
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=60)

    breaker.record_failure("hybrid_retrieval")
    breaker.record_failure("hybrid_retrieval")
    assert breaker.is_open("hybrid_retrieval") is False

    breaker.record_failure("hybrid_retrieval")
    assert breaker.is_open("hybrid_retrieval") is True


def test_breaker_state_is_scoped_per_node_name() -> None:
    breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=60)

    breaker.record_failure("hybrid_retrieval")

    assert breaker.is_open("hybrid_retrieval") is True
    assert breaker.is_open("llm_router") is False


def test_breaker_stays_open_before_cooldown_elapses() -> None:
    with patch(
        "app.infrastructure.resilience.circuit_breaker.time.monotonic",
        side_effect=[100.0, 105.0],
    ):
        breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=60)

        breaker.record_failure("hybrid_retrieval")  # opened_at = 100.0
        assert breaker.is_open("hybrid_retrieval") is True  # now=105.0, 5s < 60s cooldown


def test_breaker_half_opens_once_cooldown_elapses() -> None:
    with patch(
        "app.infrastructure.resilience.circuit_breaker.time.monotonic",
        side_effect=[100.0, 200.0],
    ):
        breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=60)

        breaker.record_failure("hybrid_retrieval")  # opened_at = 100.0
        assert breaker.is_open("hybrid_retrieval") is False  # now=200.0, 100s >= 60s cooldown


def test_breaker_success_resets_consecutive_failure_count() -> None:
    breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=60)

    breaker.record_failure("hybrid_retrieval")
    breaker.record_failure("hybrid_retrieval")
    breaker.record_success("hybrid_retrieval")
    breaker.record_failure("hybrid_retrieval")
    breaker.record_failure("hybrid_retrieval")

    # Two failures since the reset — still below threshold of 3.
    assert breaker.is_open("hybrid_retrieval") is False


def test_breaker_reopens_if_half_open_attempt_fails_again() -> None:
    with patch(
        "app.infrastructure.resilience.circuit_breaker.time.monotonic",
        side_effect=[100.0, 200.0, 200.0, 200.0],
    ):
        breaker = CircuitBreaker(failure_threshold=1, cooldown_seconds=60)

        breaker.record_failure("hybrid_retrieval")  # opened_at = 100.0
        assert breaker.is_open("hybrid_retrieval") is False  # 200.0 - 100.0 >= 60 -> half-open

        breaker.record_failure("hybrid_retrieval")  # re-trips immediately, opened_at = 200.0
        assert breaker.is_open("hybrid_retrieval") is True
