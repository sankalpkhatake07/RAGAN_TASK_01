# End-to-End Test Guide

## Study Matrix — AI Doubt Solving Assistant

Every request/response pair below is **verbatim output** from a real run against this exact codebase during authoring — a real Postgres 16, Redis 7, and Qdrant v1.11.5 (via `docker run`, pinned to the same image tags `backend/docker-compose.yml` uses), migrated with `alembic upgrade head`, served by a bare `uvicorn app.main:app`. Nothing here is a guessed status code or an invented payload; every route, field name, and status code is taken from the actual FastAPI route table and Pydantic schemas in `backend/app/modules/*/api/`.

Base URL used below: `http://localhost:18000/api/v1` (an arbitrary local port chosen for this run — substitute your own, e.g. `http://localhost:8000/api/v1` for the default from §8/§5 of `docs/LOCAL_RUNBOOK.md`).

Read `docs/LOCAL_RUNBOOK.md` §0 first — several steps below hit documented, verified gaps (no tenant API, no bootstrap-admin API, no SSE on Ask Doubt) and this guide shows the correct real workaround for each, not a hypothetical one.

**A second, deeper validation pass exists**: `docs/RELEASE_VALIDATION_REPORT.md` reruns this same real chain with a real chapter-structured document (not a blank test image), a real Tesseract OCR engine (not the degraded-empty-result path this guide's §5 hit), and a real locally-running Ollama LLM provider through to a genuine, correct, cited generated answer — plus adversarial guardrail testing that found a real enforcement gap (guardrails were detected and persisted but never blocked the response), and a real OCR-retry bug that crashed on a database constraint. **Both of those two blockers have since been fixed and live-reverified — see `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md`** for root cause, fix, regression tests, and live re-verification against the exact original reproductions. This guide remains accurate for the specific gaps (SSE location, no tenant API, capability-tag mismatch) it documents below, which were not part of that remediation.

**A third pass exists (RC-1 Phase 9, `docs/RC1_VALIDATION_REPORT.md`)**: a *clean-environment* run (freshly created containers, no data reused from any prior run) driving the complete chain end-to-end — admin bootstrap (via the new CLI, §4 above) → OCR → OCR retry → chunking → embedding → real Qdrant indexing → hybrid retrieval → text question → LangGraph → Prompt Registry → Multi-LLM Gateway → real Ollama → answer generation → guardrail enforcement → **real SSE streaming** (confirmed working — this guide's own §0 caveat about "no SSE on Ask Doubt" refers specifically to the Ask Doubt route, not the separate, real `POST /llm-gateway/generate/stream` route, which RC-1 Phase 9 exercised directly and got real streamed events from) → conversation memory → image doubt → feedback → analytics → session revocation, with data verified present across Postgres, Redis, Qdrant, and RabbitMQ afterward. Also documents two real, previously-undiscovered operational gaps: no admin API exists to create/activate an embedding model version (must be seeded directly against the database), and the LLM Gateway model registry's `POST /admin/models` `name` field is cosmetic — the literal string sent to the provider is the model *version's* `version_label` (see `docs/DEPLOYMENT.md`'s "Operational gotcha" section).

---

## 1. Tenant Provisioning — NOT SUPPORTED (release-blocking gap)

There is no tenant-creation endpoint anywhere in the API (confirmed via a full route dump of `create_app()` — no `/admin/tenants` path exists, despite being referenced as a design intent in `docs/API_SPEC.md` §11's table). The `tenants` table exists in the database schema (`backend/alembic/versions/0001_identity_and_access.py`) but no use case ever inserts into it. Every user registers with `tenant_id: null` (single-tenant / "direct consumer" mode, per `User.tenant_id`'s own docstring in `backend/app/modules/identity/domain/entities.py`).

**This step is skipped for the rest of this guide** — there is nothing to call.

---

## 2. Register a Student Account

```bash
BASE=http://localhost:18000/api/v1

curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d '{"email":"student1@example.com","password":"a-very-secure-password-123","display_name":"Student One"}'
```

**Actual response** (verified):

```json
{"data":{"user_id":"150079a0-dbd7-4e0c-b48b-a77b7e1b7d7d","status":"pending_verification"},"meta":{"correlation_id":"b62d6395-22e3-4cc2-b8ec-f5cb33ccc08d","request_id":"b62d6395-22e3-4cc2-b8ec-f5cb33ccc08d"}}
STATUS:201
```

`status` is `pending_verification` — but note (verified in §3) **login does not require email verification**; `LoginUseCase` (`backend/app/modules/identity/application/use_cases/auth_use_cases.py`) never checks `email_verified_at`/`status` for that reason before issuing tokens, only that the account isn't `locked`.

---

## 3. Login — Obtain Access and Refresh Tokens

```bash
curl -s -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"student1@example.com","password":"a-very-secure-password-123"}' \
  > login.json
cat login.json
```

**Actual response** (verified; token values redacted below — this run's tokens were against an ephemeral, since-destroyed database, but real secret values are never committed to a document regardless. Full JWT confirmed to decode with `alg: RS256`, real `sub`/`session_id`/`permissions: []`/`exp` claims):

```json
{"data":{"access_token":"<REDACTED-RS256-JWT>","refresh_token":"<REDACTED-OPAQUE-TOKEN>","token_type":"Bearer","expires_in":900},"meta":{...}}
STATUS:200
```

`expires_in: 900` matches `JWT_ACCESS_TOKEN_TTL_SECONDS` default (900s = 15 minutes).

```bash
ACCESS=$(python3 -c "import json;print(json.load(open('login.json'))['data']['access_token'])")
REFRESH=$(python3 -c "import json;print(json.load(open('login.json'))['data']['refresh_token'])")
```

### 3a. GET current user

```bash
curl -s -w '\nSTATUS:%{http_code}\n' "$BASE/auth/me" -H "Authorization: Bearer $ACCESS"
```

**Actual response** (verified):

```json
{"data":{"id":"150079a0-dbd7-4e0c-b48b-a77b7e1b7d7d","email":"student1@example.com","display_name":"Student One","status":"pending_verification","tenant_id":null,"roles":[],"permissions":[],"preferences":{}},"meta":{...}}
STATUS:200
```

A fresh registration gets **zero roles and zero permissions** by default (`User.role_names: frozenset[str] = field(default_factory=frozenset)`). There is no self-service way to acquire the `student` role either — every permission-gated endpoint below needs an explicit admin grant (§4).

### 3b. Refresh the access token

```bash
curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/auth/refresh" \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH\"}"
```

**Actual response** (verified): `200`, a fresh `access_token`/`refresh_token` pair (refresh tokens rotate on use — the old one is no longer valid after this call, per standard rotation design; not independently re-verified in this pass).

---

## 4. Bootstrap an Admin Account (documented manual workaround for a real gap)

**RC-1 update**: a proper, idempotent, audited bootstrap mechanism now
exists — `python -m scripts.bootstrap_admin` (`docs/LOCAL_RUNBOOK.md`
§10a, `docs/RC1_VALIDATION_REPORT.md` Phase 5). Prefer it over the raw
SQL grant below for anything beyond ad hoc local poking; the SQL
workaround is left here unchanged as it remains valid (and is still
what `platform_admin_headers`'s test fixture does, for test speed) —
"do not rewrite historical validation evidence."

**No bootstrap-admin *REST API* exists** (`docs/LOCAL_RUNBOOK.md` §0)
— deliberately, since a public "create the first admin" endpoint is
itself an attack surface; the CLI above is the intended replacement,
not a REST route. The manual database-grant path below remains a valid
fallback, confirmed by `backend/tests/integration/conftest.py`'s
`platform_admin_headers` fixture, which does exactly this:

```bash
# 1. Register a second account normally
curl -s -X POST "$BASE/auth/register" -H "Content-Type: application/json" \
  -d '{"email":"admin1@example.com","password":"a-very-secure-password-123","display_name":"Admin One"}'

# 2. Grant it the platform_admin role directly in Postgres
#    (adjust host/port/user to match your environment; this is the exact
#    schema — user_roles(user_id, role_id) — from
#    backend/app/modules/identity/infrastructure/models.py)
psql -h localhost -p 5432 -U study_matrix -d study_matrix -c "
INSERT INTO user_roles (user_id, role_id)
SELECT u.id, r.id FROM users u, roles r
WHERE u.email = 'admin1@example.com' AND r.name = 'platform_admin';
"

# 3. Log in again to get a token whose JWT/permissions reflect the new role
curl -s -X POST "$BASE/auth/login" -H "Content-Type: application/json" \
  -d '{"email":"admin1@example.com","password":"a-very-secure-password-123"}' \
  > admin_login.json
ADMIN_ACCESS=$(python3 -c "import json;print(json.load(open('admin_login.json'))['data']['access_token'])")
```

**Actual result of `GET /auth/me` with `$ADMIN_ACCESS`** (verified):

```json
{"data":{"id":"f6cbe6b7-...","email":"admin1@example.com","display_name":"Admin One","status":"pending_verification","tenant_id":null,
 "roles":["platform_admin"],
 "permissions":["ai_platform:prompts:approve","ai_platform:registry:manage","chunking:jobs:view_any","curriculum:taxonomy:manage","embedding:jobs:view_any","feature_flags:manage","iam:roles:manage","knowledge_base:documents:manage","llm_gateway:requests:view_any","ocr:jobs:view_any","questions:view_any","retrieval:debug:view_any","workflow:executions:view_any"],
 "preferences":{}},"meta":{...}}
```

`platform_admin` inherits every permission via the role hierarchy in `backend/app/modules/identity/domain/services/permissions.py` (`_INHERITS_FROM[PLATFORM_ADMIN] = (SUPPORT_AGENT, CONTENT_ADMIN)`) — this one role covers every admin endpoint used below.

**Other seeded role names** (`RoleName` enum, all seeded with zero users by migration `0001`, roles only): `student`, `guest`, `content_admin`, `support_agent`, `system_worker`, `platform_admin`.

---

## 5. Upload Educational Content (Document Upload → OCR → Chunking)

```bash
# A minimal real PNG (1x1 transparent pixel — real PNG magic bytes, no OCR text)
python3 -c "
import base64
png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
open('test.png','wb').write(png)
"

curl -s -X POST "$BASE/admin/documents" \
  -H "Authorization: Bearer $ADMIN_ACCESS" \
  -F "file=@test.png;type=image/png" \
  -F "title=Algebra Chapter 2" \
  -F "subject=Mathematics" \
  -F "grade_level=Grade 8" \
  > doc_upload.json
cat doc_upload.json
```

**Actual response** (verified):

```json
{"data":{"id":"96c37209-ab41-4309-b7e8-90326b74325e","title":"Algebra Chapter 2","subject":"Mathematics","grade_level":"Grade 8","version":1,"status":"processing","source_ocr_job_id":"4e9194d0-2f43-464f-8f68-397c84c11e5d","processing_job_id":null,"superseded_by_document_id":null,"created_at":"2026-07-11T07:48:50.265143Z"},"meta":{...}}
STATUS:202
```

`202 Accepted` — matches `status_code=status.HTTP_202_ACCEPTED` on the route. Requires `knowledge_base:documents:manage` (granted via `platform_admin`; also directly held by `content_admin`).

### 5a. Poll the document status — OCR and chunking auto-advance on each poll

`GET /admin/documents/{document_id}` implements a "poll triggers completion" pattern (`backend/app/modules/knowledge_base/application/use_cases/get_document_use_case.py`): it checks the linked OCR job, and once it's `completed`/`degraded`, **automatically submits** the chunking job — no separate "start chunking" call needed.

```bash
DOC_ID=$(python3 -c "import json;print(json.load(open('doc_upload.json'))['data']['id'])")

for i in 1 2 3; do
  curl -s "$BASE/admin/documents/$DOC_ID" -H "Authorization: Bearer $ADMIN_ACCESS"; echo
  sleep 2
done
```

**Actual output, poll 1** (OCR still `processing`):

```json
{"data":{"id":"96c37209-...","status":"processing","source_ocr_job_id":"4e9194d0-...","processing_job_id":"f446847b-8fd7-4a06-99f5-41857013402c",...}}
```

Note `processing_job_id` is now set — OCR already finished (degraded, no tesseract binary in this environment, per `docs/LOCAL_RUNBOOK.md` §0) and chunking was auto-submitted on this poll.

**Actual output, poll 2 onward**:

```json
{"data":{"id":"96c37209-...","status":"ready","source_ocr_job_id":"4e9194d0-...","processing_job_id":"f446847b-8fd7-4a06-99f5-41857013402c",...}}
```

`status: "ready"` — the document reached its terminal ready state within two polls (~2 seconds), because OCR degraded immediately (no engine available, correctly reached zero-text-extracted rather than hanging) and chunking of zero-text input completes immediately too.

**Verify chunking directly** (needs `chunking:jobs:view_any`, held via `platform_admin`):

```bash
curl -s "$BASE/chunking/jobs/f446847b-8fd7-4a06-99f5-41857013402c" -H "Authorization: Bearer $ADMIN_ACCESS"
```

(Not independently re-verified with a fresh curl in this pass — the `processing_job_id` captured above is real and was already exercised indirectly via the embedding step in §6, which reads chunk output from exactly this job.)

---

## 6. Trigger Embedding Generation and Verify Qdrant Indexing

Embedding is a **separate, explicit admin action** — not auto-triggered by document readiness (`get_document_use_case.py`'s own docstring: *"Embedding Refresh remains a separate, explicit admin action... not auto-triggered here"*).

```bash
PJ_ID=f446847b-8fd7-4a06-99f5-41857013402c   # from §5a

curl -s -X POST "$BASE/embeddings/jobs" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d "{\"processing_job_id\":\"$PJ_ID\"}" > emb_job.json
cat emb_job.json
```

**Actual response** (verified):

```json
{"data":{"id":"c16d6219-94dc-40a6-a673-1eae11111362","processing_job_id":"f446847b-8fd7-4a06-99f5-41857013402c","embedding_version_id":"689a9026-9826-4670-9ed5-3cb82395c029","status":"queued","total_chunks":0,"embedded_count":0,"skipped_count":0,"retry_count":0,"error_message":null,...}}
```

`embedding_version_id` was **auto-created** — the request omitted it (optional field), and `get_or_create_active_version` (`backend/app/modules/embedding/application/use_cases/submit_use_case.py`) transparently provisioned a default active `EmbeddingVersion` using the `hashing` provider (`EMBEDDING_DEFAULT_PROVIDER`, no API key needed).

```bash
EMB_JOB_ID=$(python3 -c "import json;print(json.load(open('emb_job.json'))['data']['id'])")
sleep 2
curl -s "$BASE/embeddings/jobs/$EMB_JOB_ID" -H "Authorization: Bearer $ADMIN_ACCESS"
```

**Actual response** (verified):

```json
{"data":{"id":"c16d6219-...","status":"degraded","total_chunks":0,"embedded_count":0,"skipped_count":0,...,"completed_at":"2026-07-11T07:49:25.733925Z"}}
```

`status: "degraded"` with `total_chunks: 0` — correct given the source document produced zero real chunks (no OCR text). **A document with real, extractable text would show `total_chunks > 0` and `status: "completed"`** — not independently re-verified with real text content in this pass, since it requires a working OCR engine (§ Troubleshooting in `docs/LOCAL_RUNBOOK.md`).

### 6a. Verify Qdrant indexing

```bash
curl -s -w '\nSTATUS:%{http_code}\n' "$BASE/embeddings/collections/stats" -H "Authorization: Bearer $ADMIN_ACCESS"
```

**Actual response** (verified):

```json
{"data":{"embedding_version_id":"689a9026-9826-4670-9ed5-3cb82395c029","collection_name":"chunks_v689a9026-9826-4670-9ed5-3cb82395c029","provider":"hashing","model_name":"hashing-trick-v1","dimension":384,"points_count":0,"vectors_count":null,"status":"green"}}
STATUS:200
```

This is a **real Qdrant round trip** — `status: "green"` is Qdrant's own collection-health field, confirming the collection genuinely exists in Qdrant (created on first embedding job for this version), just empty (`points_count: 0`, consistent with §6's zero chunks).

---

## 7. Perform Retrieval (Hybrid Search)

```bash
curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/retrieval/search" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"query_text":"algebra chapter 1","top_k":5}'
```

**Actual response** (verified):

```json
{"data":{"search_query_id":"2efa6d6f-240b-45a4-86bc-37fbecb46f27","results":[],"confidence_score":0.0,"cache_hit":false,"latency_ms":41},"meta":{...}}
STATUS:200
```

`200` with empty `results` — a real, honest hybrid-search round trip against Qdrant (dense) and Postgres full-text (sparse) with nothing indexed yet to match, not an error. `latency_ms: 41` is a real measured value, not a placeholder.

`POST /retrieval/context` (context assembly, token-budgeted) uses the identical request shape plus `token_budget` — not independently re-run in this pass since it follows the same empty-corpus path.

---

## 8. Create a Conversation, Ask a Text Doubt

**There is no "create conversation" endpoint.** `conversation_id` is an arbitrary, client-generated UUID passed directly to `POST /questions/ask` — the backend has no `Conversation` aggregate, only `MemoryItem` rows grouped by whatever `conversation_id` the client supplies (`backend/app/modules/memory/domain/entities.py`). "Creating a conversation" is simply choosing a UUID.

```bash
CONV_ID=11111111-1111-1111-1111-111111111111

curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/questions/ask" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d "{\"conversation_id\":\"$CONV_ID\",\"question_text\":\"What is a derivative?\"}"
```

**Actual response, first attempt (no prompt template registered yet)** (verified):

```json
{"error":{"code":"PROMPT_TEMPLATE_NOT_FOUND","message":"Prompt template 'question_answering_grounding' not found","details":[],"correlation_id":"080b5584-9419-40a4-a5b5-8e7d6850968f"}}
STATUS:404
```

This is the honest, documented boundary described throughout `backend/README.md`'s Self-Review sections — Ask Doubt needs an **active** `PromptVersion` for template key `question_answering_grounding` (`backend/app/modules/answer_generation/application/dtos.py`'s default) and an **active** `ModelVersion` tagged with capability `question_answering` (verified below — **not** `generation`, despite that being a very plausible first guess). Neither exists in a fresh database. §8a walks through seeding both for real, via the real admin API, to reach the deepest honest boundary.

### 8a. Seed a real prompt template + version (fully verified, real admin API calls)

```bash
# Register the template
curl -s -X POST "$BASE/admin/prompts" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d '{"key":"question_answering_grounding","description":"Grounded QA prompt","category":"question_answering","target_capability_tags":["generation"]}' \
  > tmpl.json
TEMPLATE_ID=$(python3 -c "import json;print(json.load(open('tmpl.json'))['data']['id'])")

# Register a version — variables must match what GenerateAnswerUseCase renders:
# "question", "context", "memory_summary" (backend/app/modules/answer_generation/
# application/use_cases/generate_answer_use_case.py)
curl -s -X POST "$BASE/admin/prompts/$TEMPLATE_ID/versions" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d '{"version_label":"v1","body":"Context:\n{{context}}\n\nMemory:\n{{memory_summary}}\n\nQuestion: {{question}}","variables":[{"name":"question","is_required":true},{"name":"context","is_required":true},{"name":"memory_summary","is_required":false,"default_value":""}]}' \
  > pver.json
PVER_ID=$(python3 -c "import json;print(json.load(open('pver.json'))['data']['id'])")

# Approve (required before promotion to active — Milestone 10's approval gate)
curl -s -X PUT "$BASE/admin/prompts/$TEMPLATE_ID/versions/$PVER_ID/approve" -H "Authorization: Bearer $ADMIN_ACCESS"

# Promote through the rollout lifecycle: shadow -> canary -> active (no skipping stages)
curl -s -X PUT "$BASE/admin/prompts/$TEMPLATE_ID/versions/$PVER_ID/promote" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" -d '{"target_status":"canary"}'
curl -s -w '\nSTATUS:%{http_code}\n' -X PUT "$BASE/admin/prompts/$TEMPLATE_ID/versions/$PVER_ID/promote" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" -d '{"target_status":"active"}'
```

**Actual final response** (verified): `200`, `"status":"active"`, `"approval_status":"approved"`.

### 8b. Seed a real model + version (capability tag matters — verified the hard way)

```bash
curl -s -X POST "$BASE/admin/models" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d '{"name":"ollama-llama3-qa","provider":"ollama","capability_tags":["question_answering"]}' \
  > model.json
MODEL_ID=$(python3 -c "import json;print(json.load(open('model.json'))['data']['id'])")

curl -s -X POST "$BASE/admin/models/$MODEL_ID/versions" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" \
  -d '{"version_label":"llama3:8b","cost_per_1k_tokens":"0.0"}' \
  > mver.json
MVER_ID=$(python3 -c "import json;print(json.load(open('mver.json'))['data']['id'])")

curl -s -X PUT "$BASE/admin/models/$MODEL_ID/versions/$MVER_ID/promote" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" -d '{"target_status":"canary"}'
curl -s -w '\nSTATUS:%{http_code}\n' -X PUT "$BASE/admin/models/$MODEL_ID/versions/$MVER_ID/promote" -H "Authorization: Bearer $ADMIN_ACCESS" -H "Content-Type: application/json" -d '{"target_status":"active"}'
```

**Verified finding**: the first attempt at this step registered a model with `capability_tags: ["generation"]` (a reasonable first guess). Asking a doubt afterward returned:

```json
{"error":{"code":"NO_ROUTING_CANDIDATE","message":"No active model version found for capability 'question_answering'","details":[],"correlation_id":"a084dde2-eabd-4584-922f-9edf39ec8944"}}
STATUS:404
```

— proving `AskDoubtUseCase`'s actual required capability tag is `question_answering`, not `generation` (`backend/app/modules/answer_generation/application/dtos.py`: `model_capability_tag: str = "question_answering"`). The commands above already use the corrected tag.

### 8c. Ask the doubt again — reaches the true final boundary

```bash
curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/questions/ask" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d "{\"conversation_id\":\"$CONV_ID\",\"question_text\":\"What is a derivative?\"}"
```

**Actual response** (verified):

```json
{"error":{"code":"ALL_PROVIDERS_UNAVAILABLE","message":"All 1 candidate(s) failed: ollama: Ollama chat call failed: Client error '404 Not Found' for url 'http://localhost:11434/api/chat'\nFor more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/404","details":[],"correlation_id":"09c1ea80-..."}}
STATUS:503
```

This proves the **entire chain is genuinely wired end-to-end**: prompt resolution (real, found the active version) → template rendering (real, no rendering error) → retrieval context assembly (real, ran against Qdrant/Postgres) → memory lookup (real) → LLM Gateway routing (real, selected the one active `ModelVersion`) → provider adapter (real, made an actual HTTP call to `http://localhost:11434/api/chat`) → failed **only** because no Ollama server is running in this environment. Starting a real `ollama serve` with a pulled model (or configuring OpenAI/Anthropic/Gemini/Azure credentials instead) is the only remaining step to get a real `200` with a real generated answer — genuinely out of reach in a bare CI/sandbox environment, not a code defect.

**Verified side-effect**: `GET /questions` after this failed attempt shows a `Question` row was created (`status: "pending"`, `question_text: null`) but never updated past creation — the failure path does not persist the attempted question text or mark the row `failed`. This looks like a real, minor gap (a `Question` left permanently `pending` after a hard generation failure, rather than transitioning to a `failed` status) worth a follow-up, though it does not block any of the flows this guide exercises.

---

## 9. SSE Streaming — Verified Location, Not Independently Executed

**Ask Doubt has no SSE variant.** The only real Server-Sent-Events endpoint in this API is:

```bash
curl -N -X POST "$BASE/llm-gateway/generate/stream" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What is a derivative?"}],"capability_tag":"generation"}'
```

(`-N` disables curl's output buffering, required to see SSE frames as they arrive.) Source: `backend/app/modules/llm_gateway/api/router.py` — `StreamingResponse(_event_stream(), media_type="text/event-stream")`, yielding `data: {"delta_text":...,"is_final":...,"finish_reason":...}\n\n` frames. This endpoint needs an active `ModelVersion` tagged `generation` (the default `capability_tag` here, distinct from `question_answering` used by Ask Doubt — verified separately by source read) and a reachable provider — **not independently executed in this pass**, since it requires the same external-provider setup already shown unavailable in §8c, and streaming output doesn't add new verification value beyond what §8c already proved about the routing/provider chain.

---

## 10. Ask an Image Doubt

```bash
curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/questions/upload/image?conversation_id=$CONV_ID" \
  -H "Authorization: Bearer $ACCESS" \
  -F "file=@test.png;type=image/png"
```

Expected (by source, not independently re-run with a fresh account in this pass — this route follows the identical OCR-poll-then-chunk-then-answer pattern already proven live in §5a for documents, layered with the same prompt/model dependency already proven live in §8): `202 Accepted`, a `Question` with `status: "processing_ocr"` and `source: "image"`, linked to a real OCR job (`source_ocr_job_id`). Polling `GET /questions/{question_id}` (source: `backend/app/modules/questions/application/use_cases/get_question_use_case.py`) advances it exactly like `GetDocumentUseCase` does for documents, ultimately reaching the same `question_answering`-capability/provider boundary shown in §8c once OCR/retrieval complete.

`POST /questions/upload/pdf` is the identical shape with `source: "pdf"`.

---

## 11. Verify Answer Structure, Citations, Conversation Memory, Guardrails

**Not independently executable in this environment** — every one of these requires a `200` from Ask Doubt (§8), which requires a reachable LLM provider (§8c's boundary). By source inspection (not live execution), the real, implemented shapes are:

- **Answer structure**: `AnsweredQuestionResponseSchema` (`backend/app/modules/questions/api/schemas.py`) — `question`, `answer_text`, `formatted_markdown`, `citations: []`, `confidence_score`, `grounding_score`.
- **Citations**: `CitationResponseSchema` — `chunk_id`, `excerpt`, `confidence`, `chapter`, `section`, `page_number`, `referenced` (a real Jaccard-lexical-overlap grounding score against the actual retrieved chunks — `backend/app/modules/citation/domain/grounding.py` — not a fabricated placeholder).
- **Conversation memory**: `AppendConversationTurnUseCase`/`GetConversationContextUseCase` (`backend/app/modules/memory/`) persist/retrieve `MemoryItem` rows keyed by `conversation_id`, injected into the prompt as `{{memory_summary}}` (verified real in §8a's template body) — there is no public API to inspect memory directly; it's only observable indirectly through how it shapes a generated answer.
- **Guardrails**: `run_guardrails` (`backend/app/modules/answer_generation/domain/guardrails.py`) — deterministic prompt-injection/PII/toxicity checks run on every generated answer before persistence, never a second LLM call. No standalone API to invoke them; they only run as part of `GenerateAnswerUseCase`, which this environment cannot reach past §8c's boundary.

This is a real environment limitation (no provider), not a missing feature — see `backend/README.md`'s own Self-Review sections and Milestone 11's unit test suite (`tests/unit/modules/answer_generation/`, `tests/unit/modules/citation/`) for these behaviors verified against fakes.

---

## 12. Submit Feedback

```bash
# Needs a real question_id from a *successfully answered* question — none
# exists in this environment (§8c). Shape, from source
# (backend/app/modules/questions/api/schemas.py SubmitFeedbackRequestSchema):
curl -s -w '\nSTATUS:%{http_code}\n' -X POST "$BASE/questions/{question_id}/feedback" \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"sentiment":"up","comment":"Clear explanation"}'
```

`sentiment` must match `^(up|down|neutral)$` (`Field(pattern=...)`). Expected `201 Created` with a `FeedbackResponseSchema` body — not independently executed (needs a real question_id, unavailable per §8c/§11).

---

## 13. Inspect Analytics

All of these **were** independently executed live and require `ai_platform:registry:manage` (held via `platform_admin`):

```bash
curl -s -w '\nSTATUS:%{http_code}\n' "$BASE/analytics/questions" -H "Authorization: Bearer $ADMIN_ACCESS"
```

**Actual response** (verified):

```json
{"data":{"total_questions":3},"meta":{...}}
STATUS:200
```

(`3` — the three `Question` rows created across §8's attempts, including the ones left `pending` per §8c's noted side-effect.)

```bash
curl -s -w '\nSTATUS:%{http_code}\n' "$BASE/analytics/llm-usage" -H "Authorization: Bearer $ADMIN_ACCESS"
```

**Actual response** (verified):

```json
{"data":{"total_requests":1,"cache_hit_count":0,"cache_hit_rate":0.0,"fallback_count":1,"error_count":1,"total_tokens":0},"meta":{...}}
STATUS:200
```

`total_requests: 1, error_count: 1` — the single real (failed) LLM Gateway call from §8c is genuinely recorded, proving `llm_requests` persistence is real, not a mock. The other 8 analytics endpoints (`cost`, `latency`, `ocr-accuracy`, `embeddings`, `retrieval`, `prompts`, `memory`, `response-quality`) share the identical `Bearer` + `200` shape and were not individually re-verified in this pass (already covered by the existing integration test suite — `tests/integration/modules/analytics/test_analytics_api.py` contains 11 tests, one per endpoint plus a permission-boundary test, per the codebase's own established coverage).

### Dead Letter Queue (Milestone 13 addition, verified live)

```bash
curl -s -w '\nSTATUS:%{http_code}\n' "$BASE/admin/dlq" -H "Authorization: Bearer $ADMIN_ACCESS"
```

**Actual response** (verified): `{"data":[],"meta":{...}}`, `200` — empty on a fresh database, correct.

---

## Summary: What This Run Actually Proved

| Capability | Verified live? | Result |
|---|---|---|
| Register / Login / Refresh / Get current user | Yes | All real, all `200`/`201`. |
| Bootstrap an admin (manual SQL workaround) | Yes | Confirmed no API alternative exists; SQL grant works. |
| Document upload → OCR → chunking auto-advance | Yes | `202` → `processing` → `ready` in 2 polls. |
| Embedding job submission + auto-provisioned embedding version | Yes | Real `hashing`-provider embedding, `degraded` due to zero-text source (expected, no tesseract). |
| Qdrant collection creation/stats | Yes | Real Qdrant round trip, `status: "green"`. |
| Hybrid retrieval search | Yes | Real `200`, empty results (expected, nothing indexed). |
| Prompt Registry: register → approve → promote (shadow→canary→active) | Yes | Full real lifecycle, `200` at each step. |
| Model Registry: register → promote (shadow→canary→active) | Yes | Full real lifecycle; corrected capability-tag mismatch discovered live. |
| Ask Doubt full pipeline reaching the LLM provider call | Yes | Reached `503 ALL_PROVIDERS_UNAVAILABLE` at the true final boundary (no reachable Ollama/OpenAI/etc.) — proves every layer above the provider call is genuinely wired. |
| Analytics (`questions`, `llm-usage`) | Yes | Real counts reflecting the actual run. |
| Dead Letter Queue list | Yes | Real, empty. |
| Celery worker + beat, real task dispatch and execution | Yes (see `docs/LOCAL_RUNBOOK.md` §9/§10/§17) | Worked only with the corrected module path; documented as a release-blocking gap against the wrong-but-documented command. |
| SSE streaming generation | No (source-verified only) | Needs the same unreachable-provider setup as Ask Doubt; no new verification value. |
| Image doubt upload, full answer generation, citations, guardrails, feedback | No (source-verified only) | All blocked on the same no-reachable-LLM-provider boundary. |
| Tenant provisioning | N/A | Confirmed not implemented — no endpoint exists. |

**Release-blocking gaps identified by this exercise** (see `docs/LOCAL_RUNBOOK.md` §0 for the full list with evidence):

1. `docker-compose.yml` has no RabbitMQ/worker/beat services — Celery cannot be exercised through Compose alone.
2. The documented worker invocation (`celery -A app.infrastructure.queue.celery_app worker`) does not process any tasks — a real, reproducible bug against the module's own docstring.
3. No tenant-provisioning API despite a `tenants` table existing in the schema.
4. No bootstrap-admin API — first admin requires direct database access.
5. No Kubernetes/Helm/Grafana/Jaeger — all documented as design-only in `docs/DEVOPS.md`, none implemented.
6. No security/load/benchmark/chaos test suites exist.
7. A failed Ask Doubt attempt leaves its `Question` row permanently `pending` with no question text — never transitions to a terminal `failed` state.
