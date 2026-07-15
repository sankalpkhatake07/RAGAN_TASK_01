"""Unit tests for `ProviderHealthTracker`."""

from app.modules.llm_gateway.infrastructure.health_tracker import ProviderHealthTracker


def test_unknown_provider_returns_default_latency() -> None:
    tracker = ProviderHealthTracker()
    assert tracker.p50_latency_ms("openai") == 5000.0


def test_p50_latency_reflects_recorded_samples() -> None:
    tracker = ProviderHealthTracker()
    for latency in (100.0, 200.0, 300.0):
        tracker.record_latency("openai", latency)
    assert tracker.p50_latency_ms("openai") == 200.0


def test_providers_are_tracked_independently() -> None:
    tracker = ProviderHealthTracker()
    tracker.record_latency("openai", 50.0)
    assert tracker.p50_latency_ms("anthropic") == 5000.0
    assert tracker.p50_latency_ms("openai") == 50.0
