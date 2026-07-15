# Performance Validation

## Study Matrix — AI Doubt Solving Assistant

RC-1 Phase 7 (`docs/RC1_VALIDATION_REPORT.md`). A **bounded local load
test**, not a k6/Locust harness (a documented scope boundary,
`README.md`'s Self-Review) and not a claim about production-scale
capacity. Every number below comes from an actually-executed request
against a real, locally-running instance (real Postgres/Redis/Qdrant,
real Tesseract, a real local Ollama LLM provider) — nothing is
extrapolated.

Tool: `backend/scripts/load_test.py`.
```bash
python -m scripts.load_test --base-url http://localhost:PORT \
  --concurrency 8 --requests-per-endpoint 20 --ai-requests 3
```

## Why deterministic and AI latency are reported separately

Mixing a database-read's millisecond-scale latency with an LLM
generation call's hundred-millisecond-to-multi-second latency in one
aggregate would hide budget violations in either direction. This tool
never does that — deterministic endpoints and the AI endpoint are
timed, aggregated, and reported in entirely separate tables.

## Results (bounded local run, concurrency=3, CPU-only Ollama qwen2.5:0.5b)

| Endpoint | Count | Errors | p50 | p95 | p99 | max |
|---|---|---|---|---|---|---|
| `GET /health/live` | 15 | 0 | 2.9ms | 22.9ms | 30.4ms | 32.3ms |
| `GET /health/ready` | 15 | 0 | 8.7ms | 46.5ms | 47.1ms | 47.2ms |
| `GET /auth/me` | 15 | 0 | 9.7ms | 17.2ms | 19.1ms | 19.6ms |
| `GET /questions` | 15 | 0 | 7.4ms | 14.1ms | 14.6ms | 14.8ms |
| `POST /retrieval/search` | 15 | 0 | 11.8ms | 18.9ms | 23.3ms | 24.3ms |
| `POST /questions/ask` (real Ollama) | 6 | 0 | 622.6ms | 899.0ms | 953.3ms | 966.8ms |

Deterministic throughput: 249.4 req/s (bounded run; not a capacity
ceiling — the actual ceiling was the app's own configured rate limiter,
see below, not this hardware).

## Against the documented performance budget (`ARCHITECTURE.md` §19)

| Stage | Budget (text doubt, 10s p95 total) | Observed |
|---|---|---|
| LLM generation (time-to-first-token + majority of stream) | ≤ 5.0s | Well under — full `ask-doubt` round trip (including retrieval + orchestration + generation) p95 was 899ms |
| RAG retrieval | ≤ 2.0s | 18.9ms p95 (standalone `retrieval/search` call) |

**No budget violations observed** in this bounded run. A production
deployment with a larger model, GPU inference, and network-hop LLM
providers will have different absolute numbers — this result
establishes that the pipeline's own overhead (auth, retrieval,
orchestration, guardrail, citation resolution) is a small fraction of
the budget, not that production latency is bounded by this laptop's
numbers.

## Real constraints discovered while building this measurement (not testing artifacts)

**Login rate limiter interaction.** The app's own registration/login
rate limiter (`10/min per IP`, `5/min per email` — functioning
correctly, verified in `docs/SECURITY_VALIDATION.md`) blocks concurrent
burst account registration. The load tool now provisions virtual-user
accounts **serially, once, before** the concurrent measurement phase —
which is also the more realistic pattern (a real user authenticates
once and reuses that session, not once per request).

**General API rate limiter.** `RATE_LIMIT_DEFAULT_MAX_REQUESTS=100`
per 60s window per client applies across all endpoints. An early,
higher-concurrency run (`--concurrency 8 --requests-per-endpoint 20`,
~800 requests in ~1s) correctly triggered this limiter (143/160 `429`s
on some endpoints) — not a defect, the rate limiter working as
designed under a burst far exceeding its configured budget. The
reported results above use a request volume sized to stay under this
limit, to measure actual per-request latency rather than rate-limiter
rejection latency.

**Wrong provider-model field (real bug, fixed).** Configuring an
Ollama-backed model for the AI-endpoint measurement initially failed
with a real `404 Not Found` from Ollama — `POST /admin/models`'s `name`
field is cosmetic; the literal string sent to the provider is the
**model version's `version_label`**
(`GenerateCompletionUseCase`/`StreamCompletionUseCase` pass
`model=candidate.version_label`, not `candidate.model.name`). See
`docs/DEPLOYMENT.md`'s "Operational gotcha" section — this is a real,
reproducible operator-configuration trap independent of load testing,
just discovered while wiring up this measurement.

## Explicitly out of scope

- No sustained soak test (this is a bounded, short run).
- No multi-node/distributed load generation.
- No production-scale concurrent-user extrapolation.
- No GPU-backed inference measurement (Ollama ran CPU-only on this
  hardware).
