# StudyMatrix AI Doubt-Solving Assistant — Backend Test Runbook

**Prepared for:** Product Testing (QA)
**Repository:** `sankalpkhatake07/RAGAN_TASK_01` → `backend/`
**Reference spec:** `StudyMatrix_AI_Doubt_Solving_Assistant_SRS.docx`
**Stack:** FastAPI (Python 3.12) · PostgreSQL 16 · Redis 7 · Qdrant 1.11.5 · JWT RS256 · Celery
**Endpoints implemented:** 106 (verified by dumping the live app's OpenAPI schema)

> How this document was built: the repo was cloned, the app was actually imported and booted, its
> route table was extracted from the running app object, and the dependency-free endpoints were hit
> live (results shown in Part 1). The data-path commands come from the repo's own `docs/E2E_TEST_GUIDE.md`,
> whose responses are marked "verified" against the exact codebase. Everything is grounded, not assumed.

---

## PART 0 — Read this first: SRS vs. actual implementation

The code does **not** match the SRS's literal API contract. The capabilities mostly exist, but the
endpoints were reorganised. **Test against the real paths below, not the SRS paths — the SRS paths 404.**

### 0.1 API endpoint cross-verification

| SRS §8 endpoint | Actually implemented as | Status |
|---|---|---|
| `POST /doubt/ask` | `POST /api/v1/questions/ask` | ✅ Renamed |
| `POST /doubt/image` | `POST /api/v1/questions/upload/image` (async, `202`) | ✅ Renamed |
| `POST /doubt/diagram` | *none* | ❌ **Missing** (see 0.3) |
| `POST /doubt/feedback` | `POST /api/v1/questions/{question_id}/feedback` | ✅ Renamed (per-question) |
| `GET /doubt/history` | `GET /api/v1/questions` | ✅ Renamed |
| `GET /doubt/citations` | *none* — citations are embedded in the answer payload | ⚠️ No standalone route |
| `GET /health` | `GET /api/v1/health/live` **and** `/health/ready` | ✅ Split liveness/readiness |

The entire `/doubt/*` namespace from the SRS became `/questions/*`, `/ocr/*`, `/retrieval/*`,
`/workflow/*`, `/embeddings/*`, and `/admin/*`. Raise this with engineering: **either the SRS or the
API needs to be updated so the contract is authoritative.**

### 0.2 Functional-requirement cross-verification

| FR | Requirement | Implementation | Verdict |
|---|---|---|---|
| FR-1 | Question Intake | `/questions/ask`, `/questions/upload/{image,pdf}` | ✅ Present |
| FR-2 | OCR Processing | `/ocr/*` module + auto-poll on documents/questions | ✅ Present (needs `tesseract` binary) |
| FR-3 | Question Classification | workflow `question_classification` node | ✅ Present |
| FR-4 | Knowledge Retrieval | `/retrieval/search`, `/retrieval/context`, hybrid (Qdrant + PG FTS) | ✅ Present |
| FR-5 | Answer Generation | `/questions/ask` → answer_generation → LLM gateway | ✅ Present (needs a live LLM provider) |
| FR-6 | Numerical Solver | *no dedicated symbolic/numeric solver found* | ❌ **Not implemented** |
| FR-7 | Diagram Generation | only a keyword "should we draw?" decision node; no renderer | ❌ **Stub only** (see 0.3) |
| FR-8 | Conversation Memory | `/memory` module, grouped by client `conversation_id` | ✅ Present |
| FR-9 | Citation Engine | citation module + `citation_assembly` node | ✅ Present (embedded in answer) |

### 0.3 Release-blocking gaps to plan test coverage around

These come from the repo's own honest `docs/LOCAL_RUNBOOK.md` §0 plus direct code inspection. **File
these as known-issues before your QA cycle so results aren't mistaken for environment problems:**

1. **FR-7 Diagram Generation is a stub.** `diagram_decision.py`'s docstring: *"actual diagram
   generation is a separate, out-of-scope module this milestone never calls."* No approved-diagram
   repository, no dynamic SVG, no AI image generation (SRS §7's three tiers are all absent). **SRS
   acceptance criterion "Diagrams generated successfully" cannot pass.**
2. **FR-6 Numerical Solver absent.** No step-by-step numeric/symbolic math engine; only text
   classification heuristics.
3. **No LLM provider in a bare environment.** `POST /questions/ask` reaches the LLM call and then
   fails with `ALL_PROVIDERS_UNAVAILABLE` unless you run Ollama or set OpenAI/Anthropic/Gemini/Azure
   keys. Plan for this — it's the single biggest thing standing between you and an end-to-end answer.
4. **No OCR engine in a bare host.** `tesseract` ships only inside the Docker image. Outside Docker,
   OCR jobs legitimately finish as `degraded` with empty text. Install `tesseract-ocr` on the host if
   testing OCR outside containers.
5. **No `conversation`/tenant/diagram REST resources.** `conversation_id` is any client-chosen UUID;
   every user is `tenant_id: null`; there is no tenant-provisioning API.
6. **Admin creation is a CLI, not an API** (`python -m scripts.bootstrap_admin`) — by design.
7. **Celery worker gotcha:** the working module path is
   `-A app.infrastructure.queue.celery_task_runner` (NOT `...celery_app`, which registers zero tasks).
   Also, `docker-compose.yml` ships **no** RabbitMQ / worker / beat services — start them manually.
8. **`POST /questions/ask` is synchronous JSON, not SSE.** The only real SSE route is
   `POST /llm-gateway/generate/stream`.
9. **A failed answer leaves the `Question` row stuck `pending`** (never transitions to `failed`) —
   worth a defect ticket.

---

## PART 1 — Live-verified boot check (already run for you)

The app was booted in a clean sandbox and these were the **actual** responses. Reproduce these first;
if they don't match, your environment (not the code) is the problem.

| Test | Command | Actual result |
|---|---|---|
| App imports & boots | `uvicorn app.main:app` | ✅ starts, 106 routes registered |
| Liveness (no deps) | `GET /api/v1/health/live` | `200 {"status":"alive"}` |
| Version | `GET /api/v1/version` | `200 {"app_name":"study-matrix-backend","version":"0.1.0","environment":"local"}` |
| Readiness (no infra up) | `GET /api/v1/health/ready` | `503` + per-dep `down` (postgres/redis/qdrant) — **correct behaviour** |
| Schema validation | `POST /api/v1/auth/register {}` | `400 VALIDATION_ERROR` listing missing `email`/`password`/`display_name` |
| Auth guard | `GET /api/v1/auth/me` (no token) | `401 UNAUTHENTICATED` |

**Note a real discrepancy:** validation errors return **HTTP 400** (custom envelope with
`correlation_id`), not the FastAPI-default `422`. Update any test asserting `422` on validation.

---

## PART 2 — Getting the backend running (step by step)

### Prerequisites
- Docker Engine + Docker Compose v2 (`docker compose version`)
- Python 3.12 + Poetry (only if running the API outside Docker)
- `openssl` (to generate the JWT key pair)
- `tesseract-ocr` on the host **only** if you test OCR outside Docker

### Step 1 — Clone and enter the backend
```bash
git clone https://github.com/sankalpkhatake07/RAGAN_TASK_01.git
cd RAGAN_TASK_01/backend
```

### Step 2 — Create `.env` and generate JWT keys
```bash
cp .env.example .env
openssl genrsa -out private.pem 2048
openssl rsa -in private.pem -pubout -out public.pem
```
Required fields with **no default** (app fails fast without them): `DATABASE_URL`, `REDIS_URL`,
`QDRANT_URL`, `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`. The first three are pre-filled in `.env.example`.
For a **shell-driven run**, export the PEM keys directly (avoids `.env` newline-escaping pain):
```bash
export JWT_PRIVATE_KEY="$(cat private.pem)"
export JWT_PUBLIC_KEY="$(cat public.pem)"
```

### Step 3 — Start infrastructure (Postgres + Redis + Qdrant)
```bash
docker compose up -d postgres redis qdrant
# wait for postgres healthcheck (pg_isready) to pass before Step 4
```
> Qdrant has no healthcheck (only `service_started`), so it can lag behind on first boot. If
> `/health/ready` reports `qdrant: down`, wait a few seconds and retry.

### Step 4 — Run database migrations
```bash
poetry install --with dev
poetry run alembic upgrade head
poetry run alembic check    # expect: "No new upgrade operations detected."
```

### Step 5 — Create the first admin (CLI, not an API)
```bash
BOOTSTRAP_ADMIN_EMAIL=admin@example.com \
BOOTSTRAP_ADMIN_DISPLAY_NAME="Platform Admin" \
  python -m scripts.bootstrap_admin      # prompts for password via getpass
```

### Step 6 — Start the API
```bash
poetry run serve
# equivalent explicit form (what the Docker image runs):
# uvicorn app.main:app --host 0.0.0.0 --port 8000
```
API base URL: `http://localhost:8000/api/v1` · Swagger UI: `/api/v1/docs` · Metrics: `/metrics`

### Step 7 — (Optional) unlock a real answer path
Ask-Doubt only returns a real answer if a live LLM provider is reachable. Cheapest local option:
```bash
ollama serve            # then: ollama pull llama3
export LLM_GATEWAY_OLLAMA_BASE_URL=http://localhost:11434
```
…or set `LLM_GATEWAY_OPENAI_API_KEY` / `..._ANTHROPIC_API_KEY` / `..._GEMINI_API_KEY`.

### Step 8 — (Optional) background workers (Celery)
`docker-compose.yml` has no broker/worker services — run manually. **Use the correct module path:**
```bash
# Worker (correct path — celery_app registers ZERO tasks, do not use it here):
celery -A app.infrastructure.queue.celery_task_runner worker --loglevel=info
# Beat scheduler (celery_app IS correct here):
celery -A app.infrastructure.queue.celery_app beat --loglevel=info
```

---

## PART 3 — Feature-by-feature test cases (mapped to the SRS)

Set up your shell once:
```bash
BASE=http://localhost:8000/api/v1
```

### TC-1 — Health & readiness (SRS §8 health, §10 availability)
```bash
curl -s -w ' [%{http_code}]\n' "$BASE/health/live"      # expect 200 {"status":"alive"}
curl -s -w ' [%{http_code}]\n' "$BASE/health/ready"     # expect 200 when infra up; 503 otherwise
curl -s -w ' [%{http_code}]\n' "$BASE/version"          # expect 200
```
**Pass:** live=200 always; ready=200 with all three deps `up`.

### TC-2 — Auth: register → login → me (SRS §9 JWT)
```bash
curl -s -w '\n[%{http_code}]\n' -X POST "$BASE/auth/register" -H "Content-Type: application/json" \
  -d '{"email":"student1@example.com","password":"a-very-secure-password-123","display_name":"Student One"}'
# expect 201, data.status = "pending_verification"

curl -s -X POST "$BASE/auth/login" -H "Content-Type: application/json" \
  -d '{"email":"student1@example.com","password":"a-very-secure-password-123"}' > login.json
ACCESS=$(python3 -c "import json;print(json.load(open('login.json'))['data']['access_token'])")
# expect 200, token_type "Bearer", expires_in 900

curl -s -w '\n[%{http_code}]\n' "$BASE/auth/me" -H "Authorization: Bearer $ACCESS"   # expect 200
```
**Checks:** login works **without** email verification (by design); JWT decodes as RS256; password
min-length = 12 enforced; account locks after 5 bad attempts.
**Negative tests:** wrong password → 401; 6th bad login → account locked; expired/garbage token → 401.

Get an **admin** token the same way after Step 5, call it `$ADMIN_ACCESS`.

### TC-3 — RBAC enforcement (SRS §9 Role-Based Access Control)
```bash
# Student token hitting an admin route must be forbidden:
curl -s -w '\n[%{http_code}]\n' "$BASE/admin/users" -H "Authorization: Bearer $ACCESS"    # expect 403
curl -s -w '\n[%{http_code}]\n' "$BASE/admin/users" -H "Authorization: Bearer $ADMIN_ACCESS" # expect 200
```
**Pass:** student = 403, admin = 200 on every `/admin/*` route.

### TC-4 — Content upload → OCR → chunking (FR-2, SRS §5/§11)
```bash
# minimal real PNG
python3 -c "import base64;open('test.png','wb').write(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))"

curl -s -X POST "$BASE/admin/documents" -H "Authorization: Bearer $ADMIN_ACCESS" \
  -F "file=@test.png;type=image/png" -F "title=Algebra Chapter 2" \
  -F "subject=Mathematics" -F "grade_level=Grade 8" > doc.json     # expect 202
DOC_ID=$(python3 -c "import json;print(json.load(open('doc.json'))['data']['id'])")

# Poll — OCR + chunking auto-advance on each GET:
curl -s "$BASE/admin/documents/$DOC_ID" -H "Authorization: Bearer $ADMIN_ACCESS"; echo
```
**Pass (with tesseract):** status goes `processing → ready`, `total_chunks > 0`.
**Expected without tesseract:** OCR `degraded`, zero chunks — engine gap, not a bug.
**Also test:** `POST /ocr/jobs/{id}/retry` (regression — this used to crash with a unique-violation;
should now succeed).

### TC-5 — Embeddings → Qdrant indexing (FR-4, SRS §6)
```bash
PJ_ID=<processing_job_id from TC-4>
curl -s -X POST "$BASE/embeddings/jobs" -H "Authorization: Bearer $ADMIN_ACCESS" \
  -H "Content-Type: application/json" -d "{\"processing_job_id\":\"$PJ_ID\"}"   # expect 200/201

curl -s -w '\n[%{http_code}]\n' "$BASE/embeddings/collections/stats" -H "Authorization: Bearer $ADMIN_ACCESS"
```
**Pass:** collection `status:"green"` (real Qdrant round-trip). With real text, `points_count > 0`.

### TC-6 — Retrieval / hybrid search (FR-4, SRS §6)
```bash
curl -s -w '\n[%{http_code}]\n' -X POST "$BASE/retrieval/search" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"query_text":"algebra chapter 1","top_k":5}'
```
**Pass:** 200 with `results`, `confidence_score`, real `latency_ms`. Empty corpus → empty results (not
an error). With indexed content, `results` non-empty and ranked.

### TC-7 — Ask a text doubt (FR-1/FR-3/FR-5/FR-9, SRS §8/§10)
```bash
CONV_ID=11111111-1111-1111-1111-111111111111
curl -s -w '\n[%{http_code}]\n' -X POST "$BASE/questions/ask" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d "{\"conversation_id\":\"$CONV_ID\",\"question_text\":\"What is a derivative?\"}"
```
**Expected sequence of honest boundaries (each proves more of the chain is wired):**
- No prompt seeded → `404 PROMPT_TEMPLATE_NOT_FOUND` (`question_answering_grounding`).
- Seed prompt + model version via `/admin/prompts/*` and `/admin/models/*` (model must be tagged
  capability `question_answering`, **not** `generation`) — see `docs/E2E_TEST_GUIDE.md` §8a/§8b.
- No LLM provider → `ALL_PROVIDERS_UNAVAILABLE`.
- Provider running (Step 7) → **`200`** with `answer`, `citations[]`, guardrail flags.
**SLA check (SRS §10):** measure wall-clock; target text response **< 5 s**.

### TC-8 — Ask an image doubt (FR-1/FR-2, SRS §8)
```bash
curl -s -w '\n[%{http_code}]\n' -X POST "$BASE/questions/upload/image?conversation_id=$CONV_ID" \
  -H "Authorization: Bearer $ACCESS" -F "file=@test.png;type=image/png"
```
**Pass:** `202 Accepted`, `status:"processing_ocr"`, `source:"image"`, linked `source_ocr_job_id`.
Poll `GET /questions/{id}` to advance. `/questions/upload/pdf` is identical with `source:"pdf"`.
**SLA (SRS §10):** image question **< 8 s**.

### TC-9 — Conversation memory (FR-8)
Ask two questions with the **same** `conversation_id`; confirm the second answer reflects context from
the first. Inspect `GET /analytics/memory`. **Pass:** memory items grouped by `conversation_id`.

### TC-10 — Citations (FR-9)
On a **successful** answer (TC-7 with a provider), assert the response `citations[]` is populated and
each entry traces to an indexed source chunk. **There is no `GET /doubt/citations` route** — citations
live inside the answer payload.

### TC-11 — Feedback (FR — SRS §12 user feedback)
```bash
curl -s -w '\n[%{http_code}]\n' -X POST "$BASE/questions/$QID/feedback" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"sentiment":"positive","comment":"clear"}'      # expect 201
```
Needs a real answered `question_id`. Admin can review via `/admin/content-approval/flagged-feedback`.

### TC-12 — Diagram generation (FR-7) — EXPECTED TO FAIL
There is no diagram endpoint and no renderer. The workflow only emits a `diagram_requests` marker when
trigger words (draw/diagram/circuit/graph…) appear. **Log the SRS §7 acceptance criterion as NOT MET.**

### TC-13 — Analytics & monitoring (SRS §12)
```bash
for m in questions llm-usage cost latency ocr-accuracy embeddings retrieval memory response-quality; do
  curl -s -w " $m [%{http_code}]\n" "$BASE/analytics/$m" -H "Authorization: Bearer $ADMIN_ACCESS" -o /dev/null
done
curl -s -w '\n[%{http_code}]\n' "$BASE/metrics" -o /dev/null   # Prometheus text (not under /api/v1)
```
**Pass:** each returns 200 for admin. Note: no Grafana/Prometheus **server** ships with compose — the
app only *exposes* `/metrics`.

### TC-14 — Rate limiting (SRS §9)
Fire the per-user question limit rapidly; expect `429` with `retry_after`. Fire login past the per-IP
(10/min) / per-email (5/min) limits; expect `429`. **Pass:** limits enforced, `Retry-After` present.

### TC-15 — Guardrails (regression — was a release blocker)
Send a fake SSN inside a question. **Pass:** it must **not** be echoed back in the answer, DB, or logs.

---

## PART 4 — Non-functional / suite-level checks

```bash
# Static + type + lint (matches CI)
poetry run ruff check app/ && poetry run ruff format --check app/ && poetry run mypy app/

# Unit + integration tests (integration spins its own PG/Redis/Qdrant via testcontainers)
poetry run pytest tests/unit --cov=app
poetry run pytest tests/integration

# OpenAPI contract validation (no live infra needed)
poetry run python scripts/validate_openapi.py

# Bounded local load / latency probe (SRS §10 SLAs)
poetry run python scripts/load_test.py

# Migration round-trip
poetry run alembic upgrade head && poetry run alembic check && poetry run alembic downgrade base
```
**Security suite:** `tests/integration/security/test_release_security_validation.py` (18 live tests).

---

## PART 5 — Suggested QA sign-off summary

| Area | Testable now | Blocked / gap |
|---|---|---|
| Auth, RBAC, sessions, rate-limit | ✅ Full | — |
| Health / readiness / version / metrics | ✅ Full | No Grafana server in compose |
| Doc upload → OCR → chunking → embedding → Qdrant | ✅ Full | OCR needs `tesseract` on host |
| Retrieval / hybrid search | ✅ Full | — |
| Ask doubt (text/image) + citations + memory | ⚠️ Path-verified | Needs a live LLM provider for a real answer |
| Feedback, analytics, DLQ | ✅ Full | — |
| **Numerical solver (FR-6)** | ❌ | Not implemented |
| **Diagram generation (FR-7 / SRS §7)** | ❌ | Stub only — acceptance criterion fails |
| SSE streaming | ✅ | Only on `/llm-gateway/generate/stream`, not Ask-Doubt |

**Top items to raise with engineering before sign-off:** (1) SRS API paths don't match the code —
reconcile the contract; (2) FR-6 and FR-7 are unmet against acceptance criteria; (3) validation
returns 400 not 422; (4) a hard generation failure leaves the `Question` row stuck `pending`.
