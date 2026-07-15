# Security Validation

## Study Matrix — AI Doubt Solving Assistant

RC-1 Phase 6 (`docs/RC1_VALIDATION_REPORT.md`). This is **automated
security validation**, run against the real, live application — **not**
a substitute for an external penetration test, and not a claim of
exhaustive coverage.

Suite: `backend/tests/integration/security/test_release_security_validation.py`
(18 tests). Run: `pytest tests/integration/security -q`.

## What this suite covers live

| Category | Coverage |
|---|---|
| Authentication | Garbage/expired/tampered-signature/wrong-signing-key/`alg=none`-forged bearer tokens all rejected (401). Revoked-session access tokens rejected even while still cryptographically unexpired (session revocation cache correctly consulted). |
| Authorization | Cross-user ownership isolation (a user cannot fetch another user's OCR job — 404, not 403, avoiding existence disclosure). Unauthenticated requests to protected endpoints rejected (401). Role/permission boundary (a student calling a `platform_admin`-gated endpoint rejected). |
| Uploads | Magic-byte/content-type mismatch at the real OCR upload endpoint rejected (4xx, not accepted-then-crashed). Oversized upload rejected. |
| API robustness | Malformed JSON body and missing-required-field payloads both return a clean 4xx with no stack trace in the response body — never a raw traceback. Every error envelope carries a non-empty `correlation_id`. Pagination boundary handling (negative/absurdly-large `limit`). |
| Secrets/logging | Login response body never echoes the submitted password. Failed-login error is identical (same status, same error code) for "correct email, wrong password" vs. "email never registered" — a user-enumeration guard. |

## What this suite deliberately does not re-test (already covered elsewhere, cross-referenced not duplicated)

- Account lockout after repeated failed logins, refresh-token reuse
  detection, login rate limiting —
  `tests/integration/modules/identity/test_auth_flows.py`,
  `tests/unit/modules/identity/application/test_auth_use_cases.py`.
- General API rate-limit headers/enforcement —
  `tests/integration/api/test_rate_limit.py`.
- Oversized/unrecognized-type/malware-flagged upload rejection at the
  use-case level — `tests/unit/modules/ocr/application/
  test_submit_use_case.py`, `tests/unit/modules/ocr/infrastructure/
  test_file_validation.py`.
- Tenant-scoped listing isolation at the repository/use-case level —
  `tests/unit/modules/identity/application/
  test_admin_directory_use_cases.py`.
- Guardrail enforcement (unsafe/PII/ungrounded answers never reach the
  client unchanged) through the real ask-doubt flow —
  `tests/integration/modules/questions/test_guardrail_enforcement.py`,
  and re-verified live again in RC-1 Phase 9 against a real LLM
  provider.

## Real defect found and fixed

**Unvalidated pagination causing an unhandled 500.** `limit`/`offset`
query parameters across every list endpoint in the codebase (~15 routes
across 10 modules) were plain `int = 20`/`int = 0` with no lower bound.
`GET /api/v1/questions?limit=-1` reached PostgreSQL unvalidated and
raised a real `asyncpg.exceptions.InvalidRowCountInLimitClauseError`,
surfaced to the client as an unhandled 500 — not a crafted exploit,
ordinary malformed client input. Fixed mechanically across every
affected router (`app/modules/{background_jobs,embedding,questions,
workflow,identity,chunking,knowledge_base,llm_gateway,ocr,
notifications}/api/router.py`): `Query(default=20, ge=1, le=100)` /
`Query(default=0, ge=0)`. Verified via `ruff`, `mypy --strict`, the
full unit+integration suite staying green, and two new regression tests
locking in the corrected 400 rejection.

## A design choice discovered, not a bug

This application deliberately maps FastAPI/pydantic schema-level
`RequestValidationError` (malformed JSON, missing required fields,
out-of-range query parameters) to HTTP **400**, reserving **422** for
domain-level `ValidationError` subclasses raised inside use cases
(`app/api/exception_handlers.py`). The security suite's assertions were
written expecting 422 initially and corrected to 400 once this was
discovered — documented here so a future contributor doesn't "fix" the
suite back to the wrong expectation.

## Explicitly out of scope

- No fuzzing, no SAST/DAST tool integration, no dependency
  vulnerability scan (a separate, valid future addition —
  `pip-audit`/`safety`/Trivy against the built image).
- No exploitation of any finding beyond confirming the vulnerable
  behavior exists and confirming the fix closes it.
- No third-party engagement or formal penetration test — recommended
  before a production launch handling real student PII, independent of
  this suite's results.
