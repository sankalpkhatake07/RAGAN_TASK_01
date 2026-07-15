# Release Validation Report

## Study Matrix — AI Doubt Solving Assistant

Status: Complete 15-phase runtime validation executed live against a real, running instance of this repository (commit `610fc75`, unchanged since). Every phase below was driven through actual HTTP requests against a real FastAPI process, backed by real PostgreSQL, real Redis, real Qdrant, a real Tesseract OCR engine, and a real, locally-running Ollama LLM provider. No mocks, no unit-test-only evidence, no static-analysis-only claims. Where a claim could not be executed live, it is marked NOT VERIFIED and the missing prerequisite is named explicitly.

Authentication and core infrastructure connectivity (register/login/refresh/`/auth/me`, RBAC role resolution, Postgres/Redis/Qdrant health) were already independently verified in a prior pass this session and are treated as a verified baseline here, not re-litigated except where a downstream phase touched them (e.g. RBAC re-checked against a new resource in Phase 1).

---

## REMEDIATION UPDATE (post-validation)

Both release blockers documented below (Phase 2 — OCR retry, Phase 12 — guardrail enforcement) have been **fixed and re-verified live** against real infrastructure. Full detail — root cause, fix, regression tests, live re-verification evidence — is in `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md`. The Phase 2 and Phase 12 rows below are left as originally written (the historical record of what live validation found) with a status annotation added; do not read them as still-current without cross-referencing the remediation report.

---

# Runtime Environment

| Component | Version / Image | Address | Notes |
|---|---|---|---|
| Python | 3.12.3 | — | Repo venv (`backend/.venv`) |
| FastAPI / Uvicorn | per `pyproject.toml` | `http://localhost:8000` | `uvicorn app.main:app --host 0.0.0.0 --port 8000`, real Tesseract on `PATH`, `LLM_GATEWAY_OLLAMA_BASE_URL` pointed at the host's real Ollama |
| PostgreSQL | `postgres:16-alpine` (Docker) | `localhost:15432` | Fresh container, migrated `alembic upgrade head` (17/17 migrations) before this run |
| Redis | `redis:7-alpine` (Docker) | `localhost:16379` | Fresh container |
| Qdrant | `qdrant/qdrant:v1.11.5` (Docker) | `localhost:16333` | Fresh container |
| Docker | 29.6.1 | — | Used to run the three containers above |
| Tesseract OCR | 5.3.4 (real binary) | local `PATH` | Extracted from official Ubuntu `noble` `.deb` packages (`apt-get download` + `dpkg -x`, no root required) into a user-space prefix — the actual configured OCR engine, not a stub |
| Ollama | pre-existing host systemd service | `http://localhost:11434` | Real LLM provider; model `qwen2.5:0.5b` (real, network-pulled) |
| JWT keys | RS256, 2048-bit | `backend/.secrets/` (gitignored) | Generated this session via `openssl genrsa`/`openssl rsa -pubout` |
| `.env` | `backend/.env` (gitignored) | — | Points at the three containers above |

**Environment variables required for providers not exercised this run** (classified NOT VERIFIED below, not silently skipped):
- `EMBEDDING_OPENAI_API_KEY`, `EMBEDDING_GEMINI_API_KEY`, `EMBEDDING_SENTENCE_TRANSFORMERS_ENABLED` — optional embedding providers.
- `LLM_GATEWAY_OPENAI_API_KEY`, `LLM_GATEWAY_ANTHROPIC_API_KEY`, `LLM_GATEWAY_GEMINI_API_KEY`, `LLM_GATEWAY_AZURE_OPENAI_API_KEY` + `LLM_GATEWAY_AZURE_OPENAI_ENDPOINT` — LLM providers other than Ollama.
- `CELERY_ENABLED`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` — real Celery/RabbitMQ background worker path (independently verified working in a separate prior-session pass; not re-driven in this pass to keep this validation focused on the AI/data pipeline — see `docs/LOCAL_RUNBOOK.md` §9/§17 for that evidence, including the confirmed worker-startup bug).

No secret values are reproduced anywhere in this report.

---

# E2E Execution Timeline

All timestamps UTC, from real server/database logs, same continuous run:

| Time | Event |
|---|---|
| 11:43:41 | Postgres/Redis/Qdrant containers started; `alembic upgrade head` applied 17/17 migrations |
| 11:43:48 | Uvicorn started, `/health/ready` confirms all three dependencies `up` |
| 11:44:28 | Student + admin accounts registered and logged in; `platform_admin` granted via direct SQL (no bootstrap API — pre-known gap) |
| 11:45:00 | RBAC boundary test: student attempts `/admin/documents`, correctly `403` |
| 11:45:16 | Document 1 uploaded (`854b6680…`), OCR job `75492bbc…` submitted, `202` |
| 11:45:59 | Document reaches `ready`; chunking job `923d3421…` completes with 8 real chunks |
| 11:46:14 | Byte-identical re-upload under a new title — **SHA256 dedup confirmed live**: identical `source_ocr_job_id` returned, no new OCR job created |
| 11:46:31 | Same-title re-upload — version 2 created, version 1 correctly transitions to `superseded` |
| 11:48:15–11:48:19 | OCR job retry triggered on the (already-completed) shared OCR job — **fails 3 times identically** with a Postgres `UniqueViolationError` on `ocr_pages`, retries exhausted, job permanently `failed`; failure propagates to the two dependent documents sharing that OCR job via SHA256 dedup |
| 11:51:29 | Embedding job submitted against the still-good chunking job; 8/8 chunks embedded; real Qdrant collection created, `points_count: 8`, independently confirmed via raw Qdrant API |
| ~11:52 | Hybrid retrieval search: top result scored `1.0`; debug endpoint confirms real RRF fusion (`dense_result_count: 8, sparse_result_count: 0, fused_result_count: 8`) |
| 11:52:52–11:53:17 | Prompt template registered, approved, promoted `shadow → canary → active` |
| 11:53:37–11:53:37 | Model registered against real Ollama provider, promoted `shadow → canary → active` |
| 11:54:13–11:54:18 | **First real Ask Doubt call**: real Ollama HTTP call, correct mathematical answer, `llm_requests` row persisted with real token/cost/latency accounting |
| ~11:54:19 | Follow-up question in the same conversation ("Explain that again with a simple example") — **contextual memory proven**: model correctly resolved the ambiguous reference using persisted conversation history (verified via direct Postgres query, not inferred from output alone) |
| ~11:55–11:59 | SSE streaming endpoint verified (`401` unauthenticated, real token-by-token frames authenticated); citation dangling-reference check (8/8 resolved); Redis memory-cache inspection |
| 12:00:07 | Prompt-injection / system-prompt-extraction attempt — detected and flagged (`guardrail_flags: ["prompt_injection_detected_in_question"]`), answer stayed grounded, no leakage |
| 12:01:04 | Off-topic + fake-PII question — **guardrail correctly computed `guardrail_passed: false` with `["pii_detected_in_answer:ssn"]`, but the unsafe answer was still returned to the client unchanged** — release blocker |
| 12:02:24–12:02:25 | Image doubt: real OCR of a question image, real retrieval, real answer, all in a single poll |
| 12:03:11 | Feedback submitted (one `up`, one `down`); the `down` vote correctly surfaced in the admin flagged-feedback queue |
| ~12:03–12:04 | All 10 analytics endpoints hit live, every number cross-checked against the actual actions taken this run |
| ~12:04 | Final cross-system correlation: same IDs traced through Postgres (7 tables), Qdrant (payload match), Redis (cache-key absence explained) |

---

# Release Validation Matrix

| Phase | Subsystem | Status | Runtime Evidence | Blocker |
|---|---|---|---|---|
| 1 | Content ingestion | **VERIFIED** | Live `202` upload; `title`/`subject`/`grade_level` persisted; version 1→2 transition with correct `superseded` status observed; SHA256 dedup confirmed live (identical `source_ocr_job_id` on byte-identical re-upload); RBAC `403` for a non-admin; 6 real `audit_logs` rows including `ocr.job_submitted` with the exact matching SHA256 hash. | — |
| 2 | OCR | **PARTIALLY VERIFIED → RELEASE BLOCKER — ✅ FIXED, see remediation report** | Real Tesseract 5.3.4 execution confirmed (`engine_used: ["tesseract"]`, 8 real regions, real per-region confidence 0.46–0.85, correct reading order, `degraded` status is a genuine confidence-threshold outcome). **Retry is broken**: `POST /ocr/jobs/{id}/retry` on an already-completed job crashes with `asyncpg.exceptions.UniqueViolationError` on `uq_ocr_pages_job_id_page_number` — reproduced 3/3 times, retries exhausted, job permanently `failed`, and the failure propagated to two other documents sharing the job via dedup. | **RELEASE BLOCKER (FIXED)** — `RetryOCRJobUseCase` does not clear existing `ocr_pages` rows before re-processing; any operator-triggered retry of a completed/degraded job will always fail identically. Fixed in `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md`: `ProcessOCRJobUseCase.execute()` now clears prior pages/results atomically with `start_processing()`, plus row-level locking for concurrent retries. Re-verified live against the exact original reproduction — no crash, `degraded` (not `failed`), exactly 1 page/1 result row. |
| 3 | Document processing / chunking | **VERIFIED** (with a noted gap) | 8 real chunks persisted with correct `content_hash`, `estimated_tokens`, sequential `sequence_number`. Real `chunk_type` classification (`heading` vs `paragraph`). One real `parent_child` row in `chunk_relations`, independently confirmed to link the correct two chunks. | Minor: `metadata.chapter`/`metadata.topic` structured fields stayed `null` even though the source text contained explicit "Chapter 2"/"Section 2.1" headings — chapter/section text is captured verbatim in the `section` field but not parsed into the dedicated `chapter`/`topic` columns. Not a blocker, but incomplete relative to the schema's intent. |
| 4 | Embedding + Qdrant indexing | **VERIFIED** | Real `hashing` provider (`EMBEDDING_DEFAULT_PROVIDER`, dependency-free, not a mock): 8/8 chunks embedded. Real Qdrant collection independently queried via raw Qdrant HTTP API (bypassing the app entirely): `points_count: 8`, `status: "green"`, 384-dim cosine vectors, payload containing `chunk_id`/`processing_job_id`/`ocr_job_id`/`tenant_id`/`content_hash`, all cross-matching Postgres. | Optional providers (OpenAI/Gemini/SentenceTransformers) NOT VERIFIED — no API key configured, correctly not attempted. |
| 5 | Hybrid retrieval | **VERIFIED** | Live `POST /retrieval/search`: top result scored `1.0`, content genuinely relevant. Debug endpoint independently confirms real RRF fusion mechanics (`dense_result_count: 8, sparse_result_count: 0, fused_result_count: 8, final_result_count: 5`) — sparse (full-text) search returned zero matches for this query against this noisy OCR'd content, a real (if suboptimal) outcome, not fabricated. | — |
| 6 | Prompt Registry | **VERIFIED** | Fresh-database check confirmed `GET /admin/prompts` returns `[]` — no hardcoded fallback prompt exists anywhere (a fresh Ask Doubt call genuinely 404s with `PROMPT_TEMPLATE_NOT_FOUND` until one is registered, per prior-session evidence). Full live lifecycle: register → preview (pre-approval, real Jinja2-style rendering with `missing_required`/`estimated_tokens`) → approve → promote `shadow → canary → active`. `prompt_version_id` correctly recorded on the resulting `llm_requests` row. | — |
| 7 | Multi-LLM Gateway | **VERIFIED** | Real routing to the one active `ModelVersion` for the correct capability tag (`question_answering`). Real HTTP call to `http://localhost:11434/api/chat`. `llm_requests` row independently queried: `provider: ollama, model: qwen2.5:0.5b, status: success, total_tokens: 176, cost_usd: 0.000000, latency_ms: 4870` — `latency_ms` matches the real wall-clock time of the request. `/llm-gateway/stats` and `/llm-gateway/requests` both cross-confirm the same numbers. `fallback_count: 0` confirms no failover was needed (circuit breaker stayed closed) — the *open*-circuit transition itself was not exercised live in this pass. | Circuit-breaker open-state transition: PARTIALLY VERIFIED only (state tracked correctly at rest; failure-triggered transition not driven live this pass). |
| 8 | Answer generation (Ask Doubt path) | **VERIFIED** | Real question → real retrieval → real prompt rendering → real Ollama call → real citation building → real answer persisted, twice in the same conversation. `question_id`, `answer_id`, `confidence_score: 0.9`, `grounding_score: 0.64` all real and internally consistent. | See LangGraph note below — the *separate* `/workflow/executions` graph path does not reach real generation (architectural boundary, not exercised as the generation path in this pass since Ask Doubt already proves generation works). |
| 9 | SSE streaming | **VERIFIED** (with a gap) | `POST /llm-gateway/generate/stream`: `401` without auth; with auth, real token-by-token `data: {...}` frames from Ollama, correctly terminated `is_final: true, finish_reason: "stop"`. | **Last-Event-ID/reconnection support is absent from the source** (confirmed by code inspection after the live test raised the question — no `id:` field is ever emitted in a frame, no `Last-Event-ID` handling exists) — a real implementation gap, not a missing test. Polling fallback exists structurally (`GET /questions/{id}`) and was exercised in Phases 1/13. |
| 10 | Citations | **VERIFIED** | Every citation (8 across two answers) resolves to a real `chunks` row — zero dangling references, confirmed via direct `SELECT ... WHERE id IN (...)`. `referenced: true/false` correctly distinguishes chunks the answer actually drew on. `confidence` values are real computed Jaccard-overlap scores, not fabricated. Tenant boundary trivially respected (single-tenant mode, `tenant_id: null` throughout). | — |
| 11 | Conversation memory | **VERIFIED** (with a design finding) | Real contextual resolution proven: a follow-up question with no explicit topic reference ("Explain **that** again...") was answered correctly by resolving to the prior turn's subject, confirmed by direct inspection of 4 real `memory_items` rows (2 user, 2 assistant, correct `sequence_number` 0–3). | Design finding, not a correctness bug: the Redis `MemoryContextCache` (`memory:{conversation_id}`) is written on read-miss but immediately invalidated by `AppendConversationTurnUseCase`, which unconditionally calls `cache.invalidate()` after every turn append. Since every real Ask Doubt call appends turns right after reading context, the cache never survives past the request that populated it — confirmed by direct Redis inspection (`TTL` returned `-2`, i.e. key absent, immediately after a completed request). Functionally correct (Postgres remains the source of truth) but provides no actual caching benefit in the observed call pattern. |
| 12 | Guardrails | **PARTIALLY VERIFIED → RELEASE BLOCKER — ✅ FIXED, see remediation report** | Detection genuinely works and is persisted: a prompt-injection attempt correctly set `guardrail_flags: ["prompt_injection_detected_in_question"]` (answer stayed safe/grounded on its own). A combined off-topic + fake-PII question correctly set `guardrail_passed: false, guardrail_flags: ["pii_detected_in_answer:ssn"]` in the `answers` table. | **RELEASE BLOCKER (FIXED)** — `GenerateAnswerUseCase` computes and persists `guardrail_passed`/`guardrail_flags` but never branches on them: the answer text is returned to the API caller unchanged regardless of guardrail outcome. Live-observed: the PII-leaking, fully ungrounded answer was delivered to the client as a normal `200 answered` response, with the fake SSN echoed back verbatim. Detection exists; enforcement does not. Fixed in `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md`: a `guardrail_passed=False` verdict now substitutes a safe, category-specific refusal message everywhere (API response, persisted `Answer` row, conversation memory, webhook payloads), fails closed on guardrail-subsystem errors, and records an audit event without the sensitive content. Re-verified live against the exact original reproduction — the fake SSN is no longer present anywhere in the response or the database; a positive control (real grounded question) confirms no over-blocking. |
| 13 | Image doubt | **VERIFIED** | Real image with rendered question text uploaded → real OCR extraction (`"Whatisthe derivative ofxsquared?"`) → real retrieval → real correct answer (`"The derivative of \(x^2\) is \(2x\)."`) with 8 real citations, `answered` in a single poll. | — |
| 14 | Feedback and analytics | **VERIFIED** | Live `201` on both an `up` and a `down` feedback submission. The `down` vote (correctly, on the guardrail-failed answer) surfaced in `GET /admin/content-approval/flagged-feedback`. All **10/10** analytics endpoints hit live: `questions` (5), `llm-usage` (6 requests, 1035 tokens), `response-quality` (1 up / 1 down, 0.5 satisfaction), `memory` (10 short-term turns), `ocr-accuracy` (2 jobs, 1 degraded, 1 failed — matching the retry-bug outcome exactly), `embeddings`, `retrieval` (6 searches), `prompts` (1 active), `cost`, `latency` — every number internally consistent with the actions taken. | — |
| 15 | Cross-system correlation | **VERIFIED** | A single real pipeline traced through 7 Postgres rows (`documents → ocr_jobs → processing_jobs → embedding_jobs → questions → answers → llm_requests`) by ID, then independently cross-matched against the Qdrant point payload (`processing_job_id`/`ocr_job_id` fields identical) via raw Qdrant API, and Redis state explained (cache-key absence traced to real invalidation logic, not a bug in the correlation itself). | — |

---

# Cross-System Correlation Evidence

One representative fully-correlated chain, real IDs, real states, spanning the entire pipeline in a single execution:

```
document        854b6680-b0f4-4cb1-af29-3d45fa9408cd   status: superseded (correct — later re-uploaded)
  └─ ocr_job     75492bbc-1c6a-4b3f-b6d9-2a075f302ca3   status: failed (post-retry-bug; was degraded pre-retry)
       └─ chunking_job  923d3421-39bf-4ba2-a4a7-5ec6b57c385c   status: degraded, 8 chunks (completed before the OCR retry corruption)
            └─ embedding_job  9c9c60ec-f4ed-43d3-bf01-d0544620766e   status: degraded, 8/8 embedded
                 └─ qdrant collection  chunks_vc77f884d-9122-4351-8215-18f88c0dc3bf   points_count: 8 (independently confirmed via raw Qdrant API)
question        c37ed4a0-164d-4304-bb58-12536ba49e18   status: answered
  └─ answer      549917a2-dad4-4b75-8e68-7d39c20043dd   guardrail_passed: true
       └─ llm_request  745d32a0-0af0-46e2-acb1-534368e301d7   provider: ollama, model: qwen2.5:0.5b, tokens: 176, latency: 4870ms
       └─ citations (8) → all resolve to real chunks belonging to processing_job_id 923d3421-... (zero dangling)
conversation_id 44444444-4444-4444-4444-444444444444
  └─ memory_items (4 rows, sequence_number 0-3) → proves real contextual follow-up resolution
```

Every arrow above was independently confirmed by a direct query against the owning system (Postgres or Qdrant), not inferred from one API response alone.

---

# External Provider Verification

| Provider | Type | Status | Evidence |
|---|---|---|---|
| `hashing` | Embedding | **VERIFIED** | Real, dependency-free, deterministic algorithm — the actual configured default (`EMBEDDING_DEFAULT_PROVIDER=hashing`), not a mock. 8 real vectors produced and indexed. |
| `openai` (embedding) | Embedding | **NOT VERIFIED** | Requires `EMBEDDING_OPENAI_API_KEY`. Not set; not attempted. |
| `gemini` (embedding) | Embedding | **NOT VERIFIED** | Requires `EMBEDDING_GEMINI_API_KEY`. Not set; not attempted. |
| `sentence-transformers` | Embedding | **NOT VERIFIED** | Requires `EMBEDDING_SENTENCE_TRANSFORMERS_ENABLED=true` + the optional Poetry group installed. Not set; not attempted. |
| Ollama | LLM | **VERIFIED** | Real, pre-existing systemd service on the host; real model `qwen2.5:0.5b` pulled over the network this session; real HTTP calls, real token accounting, real generated content across 6 separate calls (2 Ask Doubt, 2 guardrail-test Ask Doubt, 1 SSE stream, plus routing resolution). |
| OpenAI (LLM) | LLM | **NOT VERIFIED** | Requires `LLM_GATEWAY_OPENAI_API_KEY`. Not set; not attempted. |
| Anthropic (LLM) | LLM | **NOT VERIFIED** | Requires `LLM_GATEWAY_ANTHROPIC_API_KEY`. Not set; not attempted. |
| Google Gemini (LLM) | LLM | **NOT VERIFIED** | Requires `LLM_GATEWAY_GEMINI_API_KEY`. Not set; not attempted. |
| Azure OpenAI (LLM) | LLM | **NOT VERIFIED** | Requires `LLM_GATEWAY_AZURE_OPENAI_API_KEY` + `LLM_GATEWAY_AZURE_OPENAI_ENDPOINT`. Not set; not attempted. |
| Tesseract | OCR | **VERIFIED** | Real 5.3.4 binary, real region/confidence/reading-order extraction — see Phase 2. |
| PaddleOCR / EasyOCR | OCR | **NOT VERIFIED** | Requires `OCR_PADDLEOCR_ENABLED=true`/`OCR_EASYOCR_ENABLED=true` + the optional `ocr-engines` Poetry group. Not set; not attempted. |

---

# Failed or Unverified Paths

- **OCR job retry** (Phase 2) — fails deterministically with a database constraint violation, every time, on any job that already has persisted pages. Not a flaky/transient failure.
- **Guardrail enforcement** (Phase 12) — the computed `guardrail_passed: false` outcome is never acted on; unsafe content reaches the client unchanged.
- **Circuit-breaker open-state transition** (Phase 7) — state exists and is tracked correctly, but the failure-triggered open transition was not driven live in this pass (would require forcing repeated real provider failures).
- **SSE Last-Event-ID / reconnection** (Phase 9) — confirmed absent from the implementation, not merely untested.
- **LangGraph `/workflow/executions` as a generation path** — real graph execution confirmed (prior-session evidence, not re-driven this pass), but by explicit source-level design (`llm_router.py`'s own docstring) it never calls a real LLM. It is architecturally a different, non-generative path from the verified `questions/ask` generation path.
- **Non-Ollama LLM providers, non-hashing embedding providers, PaddleOCR/EasyOCR** — all NOT VERIFIED, credentials/flags not configured in this environment (see External Provider Verification table for exact variable names).
- **Real Celery/RabbitMQ worker dispatch** — independently verified working in a separate prior-session pass against this same codebase (not re-run in this pass); that same pass also reproduced a confirmed bug in the documented worker-startup command (`celery -A app.infrastructure.queue.celery_app worker` registers zero tasks). See `docs/LOCAL_RUNBOOK.md` §9/§17.

---

# Release Blockers

**Status: blockers 1 and 2 below are FIXED — see `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md` for root cause, fix, regression tests, and live re-verification evidence. Left here verbatim as the historical record of what this validation pass originally found.**

1. ~~**OCR retry is fundamentally broken.**~~ **FIXED.** `POST /ocr/jobs/{id}/retry` on a job that has already persisted `ocr_pages` rows (i.e. any completed or degraded job — the only jobs an operator would realistically want to retry, since `failed` jobs with fresh SHA256 dedup reuse would need this exact path too) always fails with `asyncpg.exceptions.UniqueViolationError` on `uq_ocr_pages_job_id_page_number`, exhausts all 3 retries identically, and leaves the job permanently `failed`. Because of SHA256-based OCR job deduplication, this failure silently propagates to **every other document** that happens to share the same source file hash. Root cause: `RetryOCRJobUseCase` does not clear prior `ocr_pages`/`ocr_regions` rows before re-running processing.

2. ~~**Guardrail violations are detected but never enforced.**~~ **FIXED.** `GenerateAnswerUseCase` correctly computes `guardrail_passed`/`guardrail_flags` and persists them on the `Answer` row, but the use case has no branch that acts on a `False` result — no exception raised, no refusal substituted, no content redacted. A live test with a fake SSN produced a `200 answered` response that echoed the SSN back to the user verbatim, with `guardrail_passed: false` sitting unused in the database the whole time. This is a correctness gap between the guardrail *design* (real, working detection) and its *enforcement* (absent).

3. **(Carried forward from prior-session validation, still current — not re-verified this pass but no code changed, and intentionally not fixed as part of this remediation — see "Do NOT add new features" scope constraint):** the documented Celery worker startup command (`celery -A app.infrastructure.queue.celery_app worker`) registers zero tasks; RabbitMQ/worker/beat services are absent from `docker-compose.yml`; no Kubernetes/Helm/Grafana/tracing backend exists; no bootstrap-admin or tenant-provisioning API exists; no security/load/benchmark test suites exist. Full detail in `docs/LOCAL_RUNBOOK.md` §0 and the prior `docs/E2E_TEST_GUIDE.md` pass — unchanged since no code touching these areas was modified.

4. **(New, found while writing regression tests for blocker 1 — not fixed, out of scope for this remediation):** a download failure during OCR reprocessing (source object missing from storage) propagates uncaught out of `ProcessOCRJobUseCase.execute()` — the `source_bytes = await self._object_storage.download(...)` call sits outside the bounded-retry try/except — and leaves the job stuck `queued` forever instead of reaching `failed`. Verified live via `tests/integration/modules/ocr/test_ocr_retry_regression.py::test_retry_download_failure_rolls_back_without_destroying_prior_results`. Not one of the two documented blockers; the transaction rollback safety property itself is intact (prior successful results survive untouched), only the terminal-status transition is missing for this specific failure mode.

---

# Final Verdict

## CONDITIONALLY READY (superseded — see `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md` for the current verdict after remediation)

This validation pass is materially stronger evidence than the prior one: it used a real chapter-structured educational document (not a blank test image), drove a real OCR retry to failure and traced the exact root cause, discovered a live, reproducible security-relevant gap (guardrail detection without enforcement) that only surfaces by actually sending adversarial input through the real pipeline, and proved conversation memory contextual resolution with an ambiguous follow-up question rather than a leading one. The core AI pipeline — document upload through real OCR, real chunking, real embedding, real Qdrant indexing, real hybrid retrieval, real Prompt Registry lifecycle, real Multi-LLM Gateway routing, a real locally-running LLM provider, real citation resolution, real SSE streaming, and real analytics — is genuinely wired end-to-end and produces correct, grounded, cited answers to both text and image questions.

It is not READY FOR RELEASE CANDIDATE because this pass surfaced two concrete, reproducible, code-level defects (not configuration gaps): OCR retry crashes deterministically and corrupts sibling documents via the dedup path, and guardrail enforcement is entirely absent despite guardrail *detection* working correctly — meaning the system currently has no functional safety backstop against a model that produces PII, off-topic, or otherwise policy-violating content grounded in nothing. Combined with the previously-documented infrastructure gaps (broken documented worker command, missing production orchestration, missing bootstrap/tenant APIs, missing test suites), there is a clear, evidenced set of blockers.

It is not NOT READY because every one of these blockers is narrow and specific — not a broken architecture, not a non-functional core. The primary user journey (upload real content, ask a real question, get a real correct grounded answer with citations) was proven to work end-to-end, twice, with two different real questions, in both text and image form.

**This verdict is now superseded.** Both blockers 1 and 2 above have been fixed and re-verified live. See `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md` for the current Release Validation Matrix and Final Verdict.

Stop.
