"""RC-1 Phase 7: bounded local load/performance validation.

Not a k6/Locust harness (a documented scope boundary, `README.md`'s
Self-Review) — a small async httpx-based tool that drives real
concurrent traffic against a real, already-running application instance
(real Postgres, real Redis, real Qdrant, and — for the AI endpoint only
— a real local Ollama provider). Every number in its report comes from
an actual executed request; nothing here is a production-scale
extrapolation from a laptop run (do not read it as one).

Deterministic API latency (health, auth, list/search endpoints) is
reported completely separately from AI-endpoint latency (ask-doubt),
which itself is broken into the sub-stages the endpoint's own response
already reports (`retrieval` vs `orchestration/LLM`), per
`docs/ARCHITECTURE.md` §19's per-stage Performance Budget — never
mixed into one aggregate number.

Usage:
    python -m scripts.load_test --base-url http://localhost:18001 \\
        --concurrency 10 --requests-per-endpoint 30
"""

import argparse
import asyncio
import statistics
import time
from dataclasses import dataclass, field
from uuid import uuid4

import httpx


@dataclass
class _EndpointStats:
    name: str
    latencies_ms: list[float] = field(default_factory=list)
    errors: int = 0

    def summary(self) -> dict[str, float | int]:
        if not self.latencies_ms:
            return {
                "count": 0,
                "errors": self.errors,
                "p50_ms": 0.0,
                "p95_ms": 0.0,
                "p99_ms": 0.0,
                "min_ms": 0.0,
                "max_ms": 0.0,
            }
        sorted_lat = sorted(self.latencies_ms)
        return {
            "count": len(sorted_lat),
            "errors": self.errors,
            "p50_ms": round(_percentile(sorted_lat, 0.50), 1),
            "p95_ms": round(_percentile(sorted_lat, 0.95), 1),
            "p99_ms": round(_percentile(sorted_lat, 0.99), 1),
            "min_ms": round(sorted_lat[0], 1),
            "max_ms": round(sorted_lat[-1], 1),
        }


def _percentile(sorted_values: list[float], pct: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * pct
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


async def _timed_request(
    client: httpx.AsyncClient, stats: _EndpointStats, method: str, url: str, **kwargs: object
) -> httpx.Response | None:
    start = time.perf_counter()
    try:
        response = await client.request(method, url, **kwargs)  # type: ignore[arg-type]
    except httpx.HTTPError:
        stats.errors += 1
        return None
    elapsed_ms = (time.perf_counter() - start) * 1000
    if 200 <= response.status_code < 300:
        stats.latencies_ms.append(elapsed_ms)
    else:
        stats.errors += 1
    return response


async def _register_and_login(client: httpx.AsyncClient) -> dict[str, str]:
    email = f"loadtest-{uuid4()}@example.com"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Load"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    token = login.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _deterministic_worker(
    base_url: str,
    requests_per_endpoint: int,
    headers: dict[str, str],
    health_stats: _EndpointStats,
    ready_stats: _EndpointStats,
    auth_stats: _EndpointStats,
    questions_stats: _EndpointStats,
    retrieval_stats: _EndpointStats,
) -> None:
    async with httpx.AsyncClient(base_url=base_url, timeout=30.0) as client:
        for _ in range(requests_per_endpoint):
            await _timed_request(client, health_stats, "GET", "/api/v1/health/live")
            await _timed_request(client, ready_stats, "GET", "/api/v1/health/ready")
            await _timed_request(client, auth_stats, "GET", "/api/v1/auth/me", headers=headers)
            await _timed_request(
                client, questions_stats, "GET", "/api/v1/questions", headers=headers
            )
            await _timed_request(
                client,
                retrieval_stats,
                "POST",
                "/api/v1/retrieval/search",
                headers=headers,
                json={"query_text": "photosynthesis energy conversion", "top_k": 5},
            )


async def _ai_worker(
    base_url: str,
    requests: int,
    headers: dict[str, str],
    ask_doubt_stats: _EndpointStats,
    provider_latencies_ms: list[float],
    retrieval_latencies_ms: list[float],
) -> None:
    async with httpx.AsyncClient(base_url=base_url, timeout=60.0) as client:
        for i in range(requests):
            start = time.perf_counter()
            response = await client.post(
                "/api/v1/questions/ask",
                headers=headers,
                json={
                    "conversation_id": str(uuid4()),
                    "question_text": f"What is the boiling point of water? (load test {i})",
                },
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            # Any non-2xx here (400/401/429/5xx) means no real answer was
            # generated — counted as an error, never mixed into the
            # latency series, since a fast-failing validation/auth
            # rejection would otherwise silently masquerade as a fast
            # LLM response.
            if not (200 <= response.status_code < 300):
                ask_doubt_stats.errors += 1
                continue
            ask_doubt_stats.latencies_ms.append(elapsed_ms)
            body = response.json().get("data", {})
            retrieval_ms = body.get("retrieval_latency_ms")
            provider_ms = body.get("generation_latency_ms") or body.get("llm_latency_ms")
            if isinstance(retrieval_ms, int | float):
                retrieval_latencies_ms.append(float(retrieval_ms))
            if isinstance(provider_ms, int | float):
                provider_latencies_ms.append(float(provider_ms))


async def run(
    base_url: str, concurrency: int, requests_per_endpoint: int, ai_requests: int
) -> None:
    health_stats = _EndpointStats("GET /health/live")
    ready_stats = _EndpointStats("GET /health/ready")
    auth_stats = _EndpointStats("GET /auth/me")
    questions_stats = _EndpointStats("GET /questions")
    retrieval_stats = _EndpointStats("POST /retrieval/search")
    ask_doubt_stats = _EndpointStats("POST /questions/ask (AI)")
    provider_latencies_ms: list[float] = []
    retrieval_latencies_ms: list[float] = []

    # Registration/login is itself rate-limited per-IP (verified in RC-1
    # Phase 6's security suite) — a real virtual user authenticates once
    # and reuses that session for the rest of its traffic, so accounts
    # are provisioned serially up front rather than one-per-request
    # inside the concurrent phase, which would trip the very rate limit
    # this load test isn't trying to test.
    ai_worker_count = min(concurrency, 3)
    async with httpx.AsyncClient(base_url=base_url, timeout=30.0) as setup_client:
        deterministic_headers = [
            await _register_and_login(setup_client) for _ in range(concurrency)
        ]
        # Reuse the first few already-provisioned deterministic accounts
        # for the AI phase instead of registering more — stays well
        # under the login rate limit's per-minute ceiling for this
        # bounded local run.
        ai_headers = deterministic_headers[:ai_worker_count]

    overall_start = time.perf_counter()

    await asyncio.gather(
        *(
            _deterministic_worker(
                base_url,
                requests_per_endpoint,
                deterministic_headers[i],
                health_stats,
                ready_stats,
                auth_stats,
                questions_stats,
                retrieval_stats,
            )
            for i in range(concurrency)
        )
    )
    deterministic_elapsed_s = time.perf_counter() - overall_start

    ai_start = time.perf_counter()
    await asyncio.gather(
        *(
            _ai_worker(
                base_url,
                ai_requests,
                ai_headers[i],
                ask_doubt_stats,
                provider_latencies_ms,
                retrieval_latencies_ms,
            )
            for i in range(ai_worker_count)
        )
    )
    ai_elapsed_s = time.perf_counter() - ai_start

    print("\n=== RC-1 Phase 7: Load/Performance Validation Report ===\n")
    print(f"Concurrency: {concurrency} workers")
    print(f"Requests per deterministic endpoint per worker: {requests_per_endpoint}")
    print(f"AI (ask-doubt) requests per worker: {ai_requests}\n")

    print("--- Deterministic API latency (no LLM involved) ---")
    total_det_requests = 0
    for stats in (health_stats, ready_stats, auth_stats, questions_stats, retrieval_stats):
        summary = stats.summary()
        total_det_requests += int(summary["count"]) + stats.errors
        print(
            f"{stats.name:30s} count={summary['count']:4d} errors={summary['errors']:3d} "
            f"p50={summary['p50_ms']:7.1f}ms p95={summary['p95_ms']:7.1f}ms "
            f"p99={summary['p99_ms']:7.1f}ms max={summary['max_ms']:7.1f}ms"
        )
    throughput = total_det_requests / deterministic_elapsed_s if deterministic_elapsed_s else 0.0
    print(f"\nDeterministic phase wall time: {deterministic_elapsed_s:.2f}s")
    print(f"Deterministic throughput: {throughput:.1f} req/s\n")

    print("--- AI endpoint latency (real LLM provider — kept separate) ---")
    ai_summary = ask_doubt_stats.summary()
    print(
        f"{ask_doubt_stats.name:30s} count={ai_summary['count']:4d} "
        f"errors={ai_summary['errors']:3d} p50={ai_summary['p50_ms']:7.1f}ms "
        f"p95={ai_summary['p95_ms']:7.1f}ms p99={ai_summary['p99_ms']:7.1f}ms "
        f"max={ai_summary['max_ms']:7.1f}ms"
    )
    if retrieval_latencies_ms:
        print(
            f"  retrieval sub-stage:   mean={statistics.mean(retrieval_latencies_ms):.1f}ms "
            f"(budget: <=2000ms, ARCHITECTURE.md §19)"
        )
    if provider_latencies_ms:
        print(
            f"  LLM provider sub-stage: mean={statistics.mean(provider_latencies_ms):.1f}ms "
            f"(budget: <=5000ms to first token, ARCHITECTURE.md §19)"
        )
    print(f"AI phase wall time: {ai_elapsed_s:.2f}s\n")

    print("--- Performance budget violations (ARCHITECTURE.md §19 / SRS.md §9) ---")
    violations = []
    if ai_summary["p95_ms"] > 10_000:
        violations.append(
            f"Text doubt p95 ({ai_summary['p95_ms']:.0f}ms) exceeds the 10s SRS.md §9 budget"
        )
    if retrieval_stats.summary()["p95_ms"] > 2_000:
        violations.append(
            f"Retrieval search p95 ({retrieval_stats.summary()['p95_ms']:.0f}ms) exceeds "
            "the 2.0s per-stage budget"
        )
    if violations:
        for v in violations:
            print(f"  VIOLATION: {v}")
    else:
        print("  No budget violations detected in this bounded local run.")


def main() -> None:
    parser = argparse.ArgumentParser(description="RC-1 bounded local load/performance validation")
    parser.add_argument("--base-url", default="http://localhost:18001")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--requests-per-endpoint", type=int, default=20)
    parser.add_argument("--ai-requests", type=int, default=3)
    args = parser.parse_args()
    asyncio.run(run(args.base_url, args.concurrency, args.requests_per_endpoint, args.ai_requests))


if __name__ == "__main__":
    main()
