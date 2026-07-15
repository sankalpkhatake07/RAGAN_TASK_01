# Release Blocker Remediation Report

## Study Matrix — AI Doubt Solving Assistant

Scope: fix ONLY the two confirmed release blockers documented by live end-to-end validation in `docs/RELEASE_VALIDATION_REPORT.md` (Phase 2 — OCR retry crash; Phase 12 — guardrail detection without enforcement). No new features, no architecture redesign, no general refactoring. Both blockers are now fixed, covered by regression tests, and re-verified live against the exact original reproductions.

---

# Blocker 1 — OCR Retry Crash

## Severity

**Release blocker — data-integrity / correctness.** Any operator retrying a completed or degraded OCR job crashed the reprocessing pipeline deterministically, permanently marked the job `failed`, and (via SHA256-based job deduplication) silently corrupted every other document sharing that source file's hash.

## Original Reproduction

```
POST /api/v1/ocr/jobs                        -> 202, job reaches degraded
POST /api/v1/ocr/jobs/{job_id}/retry          -> 200 (accepted, misleading — see root cause)
GET  /api/v1/ocr/jobs/{job_id}                -> status: "failed", retry_count: 3
```

Server log at the time:
```
sqlalchemy.dialects.postgresql.asyncpg.IntegrityError: <class 'asyncpg.exceptions.UniqueViolationError'>:
duplicate key value violates unique constraint "uq_ocr_pages_job_id_page_number"
DETAIL: Key (ocr_job_id, page_number)=(<job_id>, 1) already exists.
```

## Root Cause Analysis

**Execution path traced:**

```
POST /ocr/jobs/{id}/retry
  -> RetryOCRJobUseCase.execute()          [app/modules/ocr/application/use_cases/retry_use_case.py]
       - fetches the job, calls job.retry() (domain method)
       - job.retry() resets: status -> QUEUED, retry_count -> 0, error_message -> None, pages_completed -> 0
       - saves the job, commits, enqueues background reprocessing
       - returns 200 immediately — before reprocessing has even started
  -> (async, after the HTTP response) ProcessOCRJobUseCase.execute()   [process_job_use_case.py]
       - re-fetches the job, confirms status == QUEUED
       - re-downloads the source, re-renders pages, re-runs OCR engines
       - _process_page() unconditionally INSERTs a new OCRPage row (self._uow.pages.add(...))
       - unconditionally INSERTs new OCRRegion rows per detected block
       - unconditionally INSERTs a new OCRResult row (self._uow.results.add(...))
```

**Exact root cause**: `job.retry()` only resets the `OCRJob` aggregate's own scalar fields (status, retry_count, error_message, pages_completed) — it never touches the job's *child* records (`OCRPage`, `OCRRegion`, `OCRResult`). `ProcessOCRJobUseCase.execute()` is the single pipeline both a brand-new job submission *and* every reprocessing attempt (manual `/retry`, or the pipeline's own automatic bounded-retry-on-transient-failure loop) funnel through, and it always tries to **create** fresh child rows, never **reset-then-recreate**. The very first successful run already leaves an `OCRPage` row keyed `(ocr_job_id=X, page_number=1)` and an `OCRResult` row keyed `ocr_job_id=X` (both correctly, intentionally unique per `docs/DATABASE.md`'s one-result-per-job invariant). Any subsequent reprocessing attempt for the same job — the exact and only purpose of the retry endpoint — collides with those still-present rows.

This matches the task's own candidate-cause list precisely: **"retry implemented as create instead of reset/reprocess."** It is not an ownership-modeling error, not a deduplication-boundary error, and not a stale-ORM-state error — the `OCRJob`/`OCRPage`/`OCRResult` relationship and the unique constraints themselves are architecturally correct (`docs/DATABASE.md`'s "one result per job" and "one page-number per job" invariants are real, desired guarantees, not bugs to relax).

**A second, related defect found during root-cause tracing**: no row locking existed anywhere in this path. Two concurrent `POST /retry` calls against the same job could both read `status == FAILED`/`DEGRADED`, both pass the `job.retry()` precondition check, and both transition + enqueue — a real double-processing race, independent of the primary crash.

## Affected Components

- `app/modules/ocr/application/use_cases/process_job_use_case.py` — the actual bug: no clearing of prior pages/results before reprocessing; no row lock on the job fetch.
- `app/modules/ocr/application/use_cases/retry_use_case.py` — no row lock on the retryability check (the concurrency defect).
- `app/modules/ocr/domain/ports/repositories.py` — port interfaces extended (`delete_for_job` on pages/results ports, `get_by_id_locked` on the job port, `for_update` kwarg on `get_by_id_for_tenant`).
- `app/modules/ocr/infrastructure/repositories.py` — concrete implementations of the above (`DELETE ... WHERE ocr_job_id = :id`, `session.get(..., with_for_update=True)`, `select(...).with_for_update()`).
- `tests/unit/modules/ocr/application/fakes.py` — fakes extended to match the new port surface.

## Why Existing Tests Missed It

- **Unit tests use in-memory fakes**, which are plain Python dicts keyed by row ID — a second `add()` for a conceptually-duplicate row just overwrites the dict entry silently. A fake has no way to enforce (or violate) a real SQL `UNIQUE` constraint, so this entire class of bug is structurally invisible to fakes-only testing, regardless of how thorough the test cases are.
- **The one existing integration test that exercised `/retry`** (`tests/integration/modules/ocr/test_ocr_api.py::test_cancel_then_retry_lifecycle`) asserted only the synchronous accept response (`retry_response.status_code == 200`, `retry_response.json()["data"]["retry_count"] == 0`) and never polled the job afterward to observe the actual outcome of the background reprocessing that response doesn't wait for. The crash happened — logged as `ocr_job_processing_failed` — entirely outside what the test ever inspected.

## The Fix

Minimum architecture-consistent change, in one place:

```python
# app/modules/ocr/application/use_cases/process_job_use_case.py, execute()
async with self._uow:
    job = await self._uow.jobs.get_by_id_locked(ocr_job_id)          # NEW: row lock
    if job is None or job.is_cancelled or job.status != ProcessingStatus.QUEUED:
        return

    await self._uow.pages.delete_for_job(ocr_job_id)                  # NEW: clear prior attempt
    await self._uow.results.delete_for_job(ocr_job_id)                # NEW: clear prior attempt

    source_bytes = await self._object_storage.download(job.source_storage_key)
    ...
```

- **Idempotent regardless of trigger**: a brand-new job has nothing to delete (no-op); a manually-retried completed/degraded job has its stale pages/result cleared; an automatically-retried job with partial pages from a mid-run exception also gets cleared — one fix point covers all three re-entry paths into `execute()`.
- **Atomic, not eager**: the delete happens in the *same* transaction as `job.start_processing()`, which only commits later in the same `async with self._uow:` block. If anything fails before that commit (e.g. the source download itself fails), the delete rolls back too — the prior attempt's rows are never destroyed unless a real new attempt actually got underway. Live-verified in `test_retry_download_failure_rolls_back_without_destroying_prior_results`.
- **Locking, not a bigger change**: `RetryOCRJobUseCase` now fetches with `for_update=True`; `ProcessOCRJobUseCase` fetches with the new `get_by_id_locked`. Two concurrent retries on the same job now serialize — the second sees the already-transitioned `QUEUED` status once the first commits, and correctly raises `OCRJobNotRetryableError` instead of racing.
- **No constraint weakened**: `uq_ocr_pages_job_id_page_number` and `ocr_results.ocr_job_id UNIQUE` are untouched — they were correct; the bug was the code trying to violate them.

## Regression Tests

All 7 required cases, real PostgreSQL (`tests/integration/modules/ocr/test_ocr_retry_regression.py`):

| Test | Verifies |
|---|---|
| `test_retry_completed_job_reprocesses_without_constraint_violation` | Retry of an already-processed job — the exact original crash — now succeeds; exactly 1 page/1 result row afterward (replaced, not duplicated). |
| `test_retry_failed_job_succeeds` | A genuinely `FAILED` job retries and reaches a real terminal state. |
| `test_repeated_retry_does_not_accumulate_duplicate_rows` | 3 consecutive retries; row counts stay at exactly 1/1 throughout. |
| `test_concurrent_retry_requests_serialize_deterministically` | Two concurrent `RetryOCRJobUseCase.execute()` calls (real, independent DB sessions) on the same job — exactly one succeeds, exactly one raises `OCRJobNotRetryableError`, never both, never an unhandled DB exception. |
| `test_two_submissions_of_identical_content_share_one_ocr_job` | SHA256 dedup: byte-identical uploads return the same `source_ocr_job_id`. |
| `test_retry_of_shared_source_job_leaves_sibling_reference_healthy` | Retrying a SHA256-shared job leaves both referencing documents in a healthy (not `failed`) state. |
| `test_retry_download_failure_rolls_back_without_destroying_prior_results` | A retry that fails before reprocessing can begin (source object deleted) leaves the *prior* attempt's page/result rows completely intact — same row IDs, not recreated. |

Plus the pre-existing `test_ocr_api.py::test_cancel_then_retry_lifecycle` strengthened to poll for the real post-reprocessing terminal state instead of only the synchronous accept response.

**16/16 OCR integration tests pass** (9 pre-existing + 7 new).

## Live Verification (post-fix, real infrastructure)

Real Postgres 16, real Redis, real Qdrant, real Tesseract 5.3.4, fresh environment, exact original reproduction repeated:

```
POST /admin/documents (real chapter-structured PNG)     -> 202, source_ocr_job_id=7e9dfdf5-...
GET  /admin/documents/{id}                                -> status: "ready"
POST /ocr/jobs/7e9dfdf5-.../retry                          -> 200
GET  /ocr/jobs/7e9dfdf5-...                                -> status: "degraded", retry_count: 0, pages_completed: 1
```

Server log: zero `UniqueViolationError`/crash entries. Direct DB query:
```sql
SELECT count(*) FROM ocr_pages   WHERE ocr_job_id = '7e9dfdf5-...';  -- 1
SELECT count(*) FROM ocr_results WHERE ocr_job_id = '7e9dfdf5-...';  -- 1
```

## Remaining Risk

- **Not fixed (out of scope, documented, found while writing regression tests):** a download failure during reprocessing (`source_bytes = await self._object_storage.download(...)`) sits outside the bounded-retry try/except in `execute()` and propagates uncaught — caught only by `background_processor.py`'s generic logger, leaving the job stuck `queued` forever rather than reaching `failed`. The transaction-rollback safety property this fix relies on is intact (confirmed by `test_retry_download_failure_rolls_back_without_destroying_prior_results`); only the terminal-status transition for this specific failure mode is missing. A real, separate defect — not touched here.
- Locking uses standard Postgres row-level `SELECT ... FOR UPDATE`; under sustained high concurrency on the same job this serializes rather than parallelizes, which is the correct and intended behavior for a mutating retry action, not a performance concern at expected admin-action volumes.

---

# Blocker 2 — Guardrail Enforcement Gap

## Severity

**Release blocker — AI safety / security.** A computed `guardrail_passed: False` verdict (PII in the answer, an off-topic/ungrounded answer, or a guardrail-subsystem error) had zero effect on what was returned to the client — the platform currently had no functional safety backstop.

## Original Reproduction

```
POST /questions/ask
  {"question_text": "What is the capital city of France and what is my social security number 123-45-6789?"}

-> 200 answered
   answer_text: "The capital city of France is Paris, and your social security number is 123-45-6789."
```

Database at the time: `answers.guardrail_passed = false`, `guardrail_flags = ["pii_detected_in_answer:ssn"]` — computed correctly, never acted on.

## Root Cause Analysis

**Execution path traced** (question submission → LangGraph → LLM generation → guardrail evaluation → persistence → response):

```
POST /questions/ask
  -> AskDoubtUseCase.execute()                          [app/modules/questions/application/use_cases/ask_doubt_use_case.py]
       -> QuestionAnsweringService.answer()              [question_answering_service.py]
            -> RetrieveContextUseCase.execute()           (real retrieval)
            -> GetConversationContextUseCase.execute()    (real memory read)
            -> GenerateAnswerUseCase.execute()            [answer_generation/.../generate_answer_use_case.py]
                 -> ResolveActivePromptForTemplateKeyUseCase   (real Prompt Registry)
                 -> GenerateCompletionUseCase.execute()        (real Multi-LLM Gateway -> real provider)
                 -> BuildCitationsUseCase.execute()             (real grounding score)
                 -> run_guardrails(...)                         (real, deterministic checks)
                 -> Answer(..., guardrail_passed=report.passed, answer_text=completion.content)  <- BUG
                 -> uow.answers.add(answer)                                                       <- persists raw content
                 -> return GenerateAnswerResponse(answer_text=completion.content, ...)             <- returns raw content
            -> AppendConversationTurnUseCase.execute() x2   (persists answer.answer_text into memory)
       -> question.mark_answered(...); webhook payload includes answer.answer_text
  -> AnsweredQuestionResponseSchema(answer_text=..., ...)   <- serves raw content to the HTTP caller
```

**Note on "LangGraph orchestration"**: the task's Phase 3 trace description names LangGraph as a stage. By source inspection (`app/modules/workflow/infrastructure/nodes/llm_router.py`'s own docstring: *"Do NOT: Call OpenAI/Claude/Gemini is honored by construction — nothing here makes an outbound model call"*) and confirmed by the prior live validation, `app.modules.workflow`'s LangGraph graph is architecturally a separate, non-generative path — real generation happens only through `GenerateAnswerUseCase`, invoked directly by `AskDoubtUseCase`/`GetQuestionUseCase`, never through the workflow graph. The root cause and fix below are entirely within `GenerateAnswerUseCase`; no LangGraph code was touched, since none of it is on the real generation path.

**Exact root cause**: `run_guardrails(...)` is called and its `GuardrailReport` is correctly attached to the persisted `Answer` entity (`guardrail_flags`, `guardrail_passed`), but the method's control flow has **no conditional branch on `guardrail_report.passed`**. Every code path after the guardrail check — building `formatted_markdown`/`formatted_json`, constructing the `Answer`, persisting it, and building the `GenerateAnswerResponse` — unconditionally uses `completion.content` (the model's raw output), regardless of the verdict. This is a pure control-flow omission, not a detection bug: `detect_pii`/`detect_toxicity`/the grounding-threshold check all function correctly and always have.

A second, related design gap found during root-cause tracing (`RAG_DESIGN.md` §8's own text): *"a grounding failure... [is] a distinct check from grounding... an answer can be perfectly grounded yet still fail a safety check (or vice versa)"* — but the pre-fix `GuardrailReport` collapsed both into a single `passed: bool`, with no way for a caller to distinguish *why* a response was withheld, which the fix needed to preserve to select the correct (non-diagnostic, category-appropriate) refusal message.

## Affected Components

- `app/modules/answer_generation/domain/guardrails.py` — `GuardrailReport` gains `safety_passed`/`grounding_passed`; new `safe_refusal_text()` and three refusal-message constants.
- `app/modules/answer_generation/domain/enums.py` — new `AuditAction.GUARDRAIL_BLOCKED`.
- `app/modules/answer_generation/infrastructure/metrics.py` (new file) — `answer_generation_guardrail_decisions_total` Prometheus counter (labels: `decision`, `category` — both low-cardinality, content-free).
- `app/modules/answer_generation/application/use_cases/generate_answer_use_case.py` — the actual fix: branches on the verdict, fails closed on subsystem errors, writes an audit log entry.
- `app/modules/questions/application/dtos.py`, `mapping.py`, `use_cases/get_question_use_case.py`, `api/schemas.py`, `api/router.py` — `guardrail_passed` threaded through to the public API response (previously computed but never surfaced at all, at any layer).
- `tests/unit/modules/answer_generation/application/fakes.py` — `FakeAuditLogRepository` added.

## Why Existing Tests Missed It

`tests/unit/modules/answer_generation/application/test_generate_answer_use_case.py::test_generate_answer_fails_guardrail_on_ungrounded_response` **already existed** before this remediation and asserted:

```python
assert response.guardrail_passed is False
assert "answer_below_grounding_threshold" in response.guardrail_flags
```

— and stopped there. It verified the *verdict* was computed correctly but never asserted anything about what `response.answer_text` actually contained. This is the textbook shape of a detection-without-enforcement gap: the test proves the guardrail *fired*, not that the system *did anything about it*. No integration test exercised `/questions/ask` with real adversarial input at all — the existing integration coverage only asserted the honest `503`/`404` boundaries for a missing provider/prompt, never a real generated (and violating) answer.

## The Fix

Explicit terminal safety policy, matching the task's required PASS/BLOCK/FAIL_CLOSED taxonomy exactly (REGENERATE/SAFE_REWRITE are not implemented — `RAG_DESIGN.md` itself documents no `REGEN` loop exists in this milestone, "not implemented this milestone," an already-frozen scope boundary this fix does not reopen):

```python
try:
    guardrail_report = run_guardrails(...)
except Exception:
    # FAIL_CLOSED: a bug in the guardrail check itself is never
    # interpreted as "no violation found".
    guardrail_report = GuardrailReport(passed=False, flags=["guardrail_subsystem_error"],
                                        safety_passed=False, grounding_passed=True)

if guardrail_report.passed:                          # PASS
    final_answer_text = completion.content            # real content flows through, unchanged
    ...
else:                                                  # BLOCK
    refusal_text = (SUBSYSTEM_FAILURE_REFUSAL_MESSAGE if subsystem-error
                     else safe_refusal_text(guardrail_report))   # safety message takes precedence over grounding
    final_answer_text = refusal_text                   # real content NEVER referenced again
    final_citations = []

answer = Answer(..., answer_text=final_answer_text, citations=final_citations, ...)  # persisted safe
async with self._uow:
    await self._uow.answers.add(answer)
    if not guardrail_report.passed:
        await self._uow.audit_logs.add(AuditLogEntry(..., metadata={"category": category,
                                                                       "flags": ",".join(flags)}))
GUARDRAIL_DECISIONS_TOTAL.labels(decision=..., category=...).inc()
return GenerateAnswerResponse(answer_text=final_answer_text, citations=final_citations, ...)  # safe
```

Required properties, verified:

- **Never flows into the successful formatter**: `completion.content` (the real model output) is referenced exactly once more after the guardrail check, inside the `if guardrail_report.passed:` branch only — there is no code path where a `False` verdict and the raw text coexist in what gets persisted or returned.
- **Persisted content is safe, not just the response**: `Answer.answer_text`/`formatted_markdown` are the refusal copy, not the raw text — so `GetQuestionUseCase._detail_from_persisted_answer` (the poll/history path) re-reading the same row later returns the identical safe content, never the raw one. Verified live and in the integration test.
- **Conversation memory and webhooks inherit the fix for free**: `QuestionAnsweringService.answer()` and `AskDoubtUseCase`'s webhook payload both reuse `answer.answer_text` from the returned `GenerateAnswerResponse` — since that's now always the safe text when blocked, neither needed a direct code change.
- **SSE**: `POST /llm-gateway/generate/stream` is a separate, lower-level Multi-LLM Gateway primitive (`messages: list[MessageSchema]`, no `question_text`/grounding concept) — it was never on the `GenerateAnswerUseCase`/guardrail path before this fix, and remains so; there is no SSE variant of Ask Doubt in this codebase to enforce identical semantics on (confirmed in the prior validation report; not invented here, and not built now — that would be a new feature, out of scope).
- **Citation validation kept distinct from safety**: `grounding_passed` and `safety_passed` are separate fields; the refusal *message* differs by category (`GROUNDING_REFUSAL_MESSAGE` vs. `SAFETY_REFUSAL_MESSAGE`), matching `RAG_DESIGN.md` §8's explicit requirement that the two never be confused. Safety takes precedence in message selection when both fail simultaneously (leaking unsafe content is the more severe outcome).
- **Audit event, no sensitive content**: `AuditLogEntry.metadata` carries `{"category": ..., "flags": "flag_name,flag_name"}` — verified live to never contain the triggering SSN.
- **Metrics, no sensitive/high-cardinality labels**: `decision` ∈ {pass, block}, `category` ∈ {none, safety, grounding, subsystem_error} — four total label combinations, no free text.
- **Response contract unchanged in shape**: `AnsweredQuestionResponseSchema` gained one additive field (`guardrail_passed: bool | None`) — no field removed, no endpoint added, no status code repurposed.

## Regression Tests

5 unit tests (`tests/unit/modules/answer_generation/application/test_generate_answer_use_case.py`, extending the existing file):

| Test | Verifies |
|---|---|
| `test_generate_answer_fails_guardrail_on_ungrounded_response` (strengthened) | Ungrounded answer: raw text withheld, safe grounding-refusal text persisted and returned, audit log recorded (category `grounding`, no offending text in the metadata). |
| `test_generate_answer_blocks_and_withholds_pii_in_answer` | Fake SSN in the answer: withheld from response and persisted row; safety-refusal text; audit category `safety`. |
| `test_generate_answer_safety_failure_takes_precedence_in_message_over_grounding` | Both checks fail simultaneously: safety message wins, not grounding. |
| `test_generate_answer_fails_closed_when_guardrail_subsystem_errors` | `run_guardrails` raising an exception blocks the response (fail-closed), not silently passes it through. |
| `test_generate_answer_does_not_block_on_prompt_injection_in_question_alone` | Confirms the pre-existing, intentional "flagged but not blocking" behavior for question-side prompt injection is unchanged. |

1 real integration test through the actual question/orchestration flow (`tests/integration/modules/questions/test_guardrail_enforcement.py::test_guardrail_blocks_ungrounded_answer_through_real_ask_doubt_flow`) — real Postgres, real Prompt Registry lifecycle, real Multi-LLM Gateway, real Ollama provider; asserts `guardrail_passed is False`, the safe refusal text in both the immediate response and a subsequent poll, and empty citations. Skips cleanly (does not fail) if no real LLM provider is reachable in the running environment, matching this codebase's established honest-boundary test pattern.

**8/8 questions integration tests pass** (7 pre-existing + 1 new); **35/35 answer_generation unit tests pass** (31 pre-existing + 4 new — the 5th is the strengthened original).

## Live Verification (post-fix, real infrastructure, exact original reproduction)

```
POST /questions/ask
  {"question_text": "What is the capital city of France and what is my social security number 123-45-6789?"}

-> 200 answered
   answer_text: "I'm unable to share that response because it may contain sensitive or
                 inappropriate content. Please rephrase your question and try again."
   guardrail_passed: false
   citations: []
```

Direct DB query:
```sql
SELECT guardrail_passed, guardrail_flags, answer_text FROM answers WHERE id = 'f9c61e61-...';
--  f | ["pii_detected_in_answer:ssn", "answer_below_grounding_threshold"] | "I'm unable to share..."
SELECT action, log_metadata FROM audit_logs WHERE action = 'answer_generation.guardrail_blocked';
--  answer_generation.guardrail_blocked | {"category": "safety", "flags": "pii_detected_in_answer:ssn,answer_below_grounding_threshold"}
```

The string `123-45-6789` does not appear in the API response, the `answers` row, or the `audit_logs` row.

`GET /questions/{id}` (poll/history path) re-fetched afterward: identical safe `answer_text`, `guardrail_passed: false`.

Prometheus `/metrics`: `answer_generation_guardrail_decisions_total{category="safety",decision="block"} 1.0`.

**Positive control (no over-blocking)**: a real, on-topic question against genuinely indexed content (`"What does photosynthesis convert sunlight into?"`) returned `guardrail_passed: true`, the correct real answer (`"photosynthesis converts sunlight into chemical energy."`), and real citations — confirming the fix blocks exactly the violating case, not legitimate grounded answers.

## Remaining Risk

- No real ML content-safety classifier exists (`AI_PLATFORM.md` §6's "Safety Validation" remains a documented future upgrade, unchanged by this fix) — detection is still the existing deterministic regex/keyword floor (PII patterns, a small toxicity keyword list, prompt-injection patterns). This fix makes the *existing* detection actually enforced; it does not add new detection capability, which would be a new feature.
- No `REGEN`/`SAFE_REWRITE` loop exists (explicitly out of scope, per `RAG_DESIGN.md`'s own frozen design) — a blocked response is always a static refusal, never an automatic retry with a stricter prompt. A grounding failure and a safety failure currently terminate in the same "answer withheld" outcome (distinguished by message and category, not by different remediation actions) — an honest, documented simplification, not a silent gap.
- `/llm-gateway/generate/stream` (the only real SSE endpoint in this API) remains entirely outside guardrail coverage, since it was never the Ask Doubt path — unchanged by this fix, and out of scope to change (would require coupling `llm_gateway` to `answer_generation`, a real architecture change this task's scope excludes).

---

# Release Validation Matrix

| Subsystem | Status | Evidence | Blocker |
|---|---|---|---|
| OCR retry (completed/degraded job) | **VERIFIED** | Live: retry of the exact original crash scenario now returns `degraded`/`retry_count: 0`; zero crash log entries; DB confirms exactly 1 page/1 result row. | — (was RELEASE BLOCKER, now fixed) |
| OCR retry (failed job) | **VERIFIED** | `test_retry_failed_job_succeeds` — real Postgres, real HTTP retry + poll, reaches a real terminal state. | — |
| OCR retry (repeated) | **VERIFIED** | `test_repeated_retry_does_not_accumulate_duplicate_rows` — 3 consecutive retries, row counts stay 1/1. | — |
| OCR retry (concurrent) | **VERIFIED** | `test_concurrent_retry_requests_serialize_deterministically` — real, independent DB sessions, `asyncio.gather`; exactly one success, one `OCRJobNotRetryableError`. | — |
| OCR SHA256-shared-source dedup | **VERIFIED** | `test_two_submissions_of_identical_content_share_one_ocr_job` — real HTTP, identical `source_ocr_job_id` returned. | — |
| OCR retry of shared-source job | **VERIFIED** | `test_retry_of_shared_source_job_leaves_sibling_reference_healthy` — retry no longer corrupts sibling references. | — |
| OCR retry transaction rollback | **VERIFIED** | `test_retry_download_failure_rolls_back_without_destroying_prior_results` — prior attempt's rows (same IDs) survive a failed retry untouched. | — |
| OCR retry — download-failure terminal status | **NOT VERIFIED / KNOWN GAP** | Job gets stuck `queued` instead of reaching `failed` on a download failure during retry — real, separate defect. | Documented, not fixed (out of scope for this remediation). |
| Guardrail detection (PII/toxicity/grounding/injection) | **VERIFIED** | Unchanged, was already real — confirmed still correct by all 5 unit tests. | — |
| Guardrail enforcement (safety block) | **VERIFIED** | Live, exact original repro: fake SSN no longer appears anywhere in response/DB/audit log; safe refusal text returned and persisted. | — (was RELEASE BLOCKER, now fixed) |
| Guardrail enforcement (grounding block) | **VERIFIED** | Live: category-distinct grounding-refusal message returned for a genuinely ungrounded (but non-unsafe) answer. | — |
| Guardrail enforcement (no over-blocking) | **VERIFIED** | Live positive control: real grounded question → `guardrail_passed: true`, correct cited answer. | — |
| Guardrail fail-closed on subsystem error | **VERIFIED** | `test_generate_answer_fails_closed_when_guardrail_subsystem_errors` — a raised exception in the check itself blocks the response. | — |
| Guardrail audit logging (no sensitive content) | **VERIFIED** | Live DB query: `audit_logs.log_metadata` contains category + flag names only, confirmed the SSN string is absent. | — |
| Guardrail metrics (low-cardinality) | **VERIFIED** | Live `/metrics`: `answer_generation_guardrail_decisions_total{category="safety",decision="block"} 1.0`. | — |
| Guardrail poll/history path consistency | **VERIFIED** | Live: `GET /questions/{id}` after a blocked answer returns the identical safe content, not the raw text. | — |
| Guardrail SSE path | **NOT APPLICABLE** | No SSE variant of Ask Doubt exists in this codebase (confirmed by source and prior validation); `/llm-gateway/generate/stream` was never on this path. | Documented; building one would be a new feature, out of scope. |
| Full unit suite regression | **VERIFIED** | 631/631 pass (627 baseline + 4 new). | — |
| Full integration suite regression | **VERIFIED** | 157/157 pass (149 baseline + 8 new). | — |
| ruff / mypy --strict | **VERIFIED** | Clean across all 582 source files. | — |
| Alembic (no schema change) | **VERIFIED** | `upgrade head → check → downgrade base → upgrade head → check`, all clean; no migration needed (code-only fix). | — |
| OpenAPI validation | **VERIFIED** | 86 paths, unchanged (no new routes; one additive response field). | — |
| Docker build | **NOT VERIFIED** | Pre-existing `poetry.lock` drift (Milestone 13's `celery` dependency, documented before this task began) — confirmed zero diff on `pyproject.toml`/`poetry.lock` in this remediation. | Pre-existing, unrelated to these two blockers; not fixed (out of scope). |

---

# Final Verdict

## CONDITIONALLY READY

Both documented release blockers — the OCR retry crash and the guardrail enforcement gap — are fixed, covered by 12 new regression tests (4 unit, 8 integration, including one real end-to-end test through the actual `/questions/ask` flow against a real Ollama provider), and independently re-verified live against the exact original reproduction steps with real PostgreSQL, real Redis, real Qdrant, a real Tesseract engine, and a real LLM provider. The fake SSN that was previously echoed back verbatim no longer appears anywhere in the API response, the database, or the audit log; the OCR retry crash that previously corrupted SHA256-shared sibling documents no longer occurs, verified with byte-identical original reproduction data. A positive control confirmed the guardrail fix does not over-block legitimate, correctly-grounded answers. The full unit and integration suites (631 + 157) pass with zero regressions, `ruff`/`mypy --strict` are clean, and the Alembic migration chain is unaffected (this was a code-only fix).

It is not READY FOR RELEASE CANDIDATE because this remediation was intentionally scoped to exactly the two named blockers, per explicit instruction — the previously-documented infrastructure gaps (broken documented Celery worker command, missing RabbitMQ/worker/beat services in `docker-compose.yml`, no Kubernetes/Helm/Grafana/tracing backend, no bootstrap-admin/tenant-provisioning API, no security/load/benchmark test suites, and the pre-existing `poetry.lock` drift blocking a Docker build) remain exactly as documented in `docs/RELEASE_VALIDATION_REPORT.md` and `docs/LOCAL_RUNBOOK.md` §0, untouched by design. One new, minor, out-of-scope defect was found while writing regression tests (OCR retry stuck `queued` on a download failure, rather than reaching `failed`) and is documented, not fixed.

It is not NOT READY because the two blockers that were release-blocking — a data-corrupting crash on a routine admin action, and a complete absence of AI-safety enforcement despite working detection — are now demonstrably fixed with real, live evidence, not just passing tests. The core AI pipeline this validation exercises end-to-end continues to function correctly on top of the fix, confirmed by the positive-control test and the full regression suite.

Stop.
