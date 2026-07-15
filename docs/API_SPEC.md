# API Specification
## Study Matrix — AI Doubt Solving Assistant

Version: v1.10 · Status: Milestone 13 (Phase 1, in progress) — Production Readiness: Background Workers · Style: REST + OpenAPI 3.1

---

## 0j. Changelog (v1.9 → v1.10, Milestone 13 Phase 1)

Milestone 13 is Production Readiness. Phase 1 (Background Workers) delivers a real, RabbitMQ-backed second `QueuePort` adapter — `CeleryQueueAdapter` — alongside the existing in-process `BackgroundTasksQueueAdapter`, switched by the `celery_enabled` setting with zero application-layer change on either side, plus the Dead Letter Queue this document's Admin API table has referenced (as a stub row) since Milestone 1.

| Change | Detail |
|-----|--------|
| `/admin/dlq` implemented | §11's `GET /admin/dlq` and `POST /admin/dlq/{id}/replay` are now real — see the updated rows in §11's table and their detailed shapes immediately below it. Entries are written by `app.infrastructure.queue.celery_task_runner` when a Celery task exhausts the new, foundation-level `RetryEngine`'s bounded retries; replay re-enqueues through the same `QueuePort` the original task used. Gated by the existing `ai_platform:registry:manage` permission (the same operator-only surface the Analytics Dashboard already uses), not a new permission. |
| Background Workers infrastructure (not a public API surface) | Celery + RabbitMQ broker / Redis result backend; Celery Beat dispatches `memory.expire_stale` hourly (the Scheduler requirement) — closes a gap `ExpireStaleMemoryUseCase`'s own docstring had flagged as "not yet wired" since Milestone 11. No new endpoints; documented here because it's the mechanism `/admin/dlq` entries come from. |

## 0i. Changelog (v1.8 → v1.9, Milestone 12)

Milestone 12 is the largest single addition to this document — it implements every Student and Admin feature that had been designed but not yet exposed as an API, across six phases. New endpoint groups (all under `/api/v1`):

| Group | Endpoints | Notes |
|---|---|---|
| **Question Orchestration** (§4, new) | `POST /questions/ask`, `POST /questions/upload/image`, `POST /questions/upload/pdf`, `GET /questions`, `GET /questions/search`, `GET /questions/{id}`, `PUT /questions/{id}/bookmark`, `PUT /questions/{id}/favorite`, `POST /questions/{id}/feedback` | The first real caller connecting Retrieval (M7), Memory (M11), and Answer Generation (M11). Upload endpoints link to an OCR job and lazily (poll-triggered) complete once OCR finishes, mirroring the same pattern `knowledge_base` document processing uses. |
| **Content Approval** (§11, new) | `GET /admin/content-approval/flagged-feedback` | Admin review queue of `down`-rated feedback, gated by `questions:view_any`. |
| **Profile / Settings** (§2, new) | `PUT /auth/me`, `GET`/`PUT /auth/me/settings` | Self-service — gated by authentication alone, no new permission. `preferences` is a free-form JSON bag. |
| **Knowledge Base Admin** (§5, new) | `POST /admin/documents`, `GET /admin/documents`, `GET /admin/documents/{id}` | Document Upload/Versioning — closes the `documents` table gap `RAG_DESIGN.md`/`DATABASE.md` referenced since Milestone 0. Re-uploading an existing title creates the next version and marks the prior one `superseded`. |
| **Curriculum Admin** (§5, new) | `POST/PUT/DELETE /admin/curriculum/nodes`, `GET /admin/curriculum/nodes` | Subject/Chapter/Topic Management modeled as one hierarchical resource (a `node_type` discriminator), not three separate endpoint groups — a deliberate scope decision (see `README.md`'s Milestone 12 section). |
| **User / Role Management** (§11, extended) | `GET /admin/users` (new), `GET /admin/roles` (new) | Closes a gap this document referenced (`/admin/users` GET) since Milestone 3 but never implemented; role assignment (`PUT /admin/users/{id}/roles`) has existed since Milestone 2. |
| **Analytics** (§12, implemented) | `GET /analytics/{questions,llm-usage,cost,latency,ocr-accuracy,embeddings,retrieval,prompts,memory,response-quality}` | All 10 named metrics, gated by `ai_platform:registry:manage`. Every number is a real, composed query against an existing table — no fabricated data. |
| **Notifications** (§13, new) | `GET /notifications` | Self-service delivery history (Email + Webhook). Sending is triggered internally (e.g. `POST /questions/ask` accepts an optional `notify_webhook_url`), not by a public arbitrary-send endpoint. |

**Not implemented this milestone** (flagged, not silently substituted): a public "send notification" endpoint (no legitimate use case for one this milestone); document-scoped Embedding Refresh as a distinct endpoint (the existing `POST /embeddings/reindex` from Milestone 6 already covers it against the chunking job a document produces); a moderation *action* endpoint for Content Approval (only the review-queue *read* side — flagging a concrete approve/reject verb was out of this milestone's named scope).

| Change | Detail |
|-----|--------|
| Prompt Management Platform API implemented | §11 gains 7 new `/admin/prompts/...` endpoints (update/delete template, approve/reject/rollback/preview/diff/history) — see the new rows in §11's table and their detailed request/response shapes immediately below the table. `approve`/`reject` are gated by a new, narrower permission (`ai_platform:prompts:approve`) distinct from the existing `ai_platform:registry:manage` used by every other prompt/model admin endpoint. |

## 0g. Changelog (v1.6 → v1.7, Milestone 7)

| Change | Detail |
|-----|--------|
| Retrieval API implemented | New §3c `/retrieval/...` endpoints — hybrid (dense+sparse) search, context assembly, debug transparency, and aggregate statistics. Unlike every prior module, these are synchronous (no `202`/job-polling shape) — a search is answered within one request. |

## 0f. Changelog (v1.5 → v1.6, Milestone 6)

| Change | Detail |
|-----|--------|
| Embedding API implemented (documented retroactively) | New §3b `/embeddings/...` endpoints — index a chunking job's output, poll status, list history, cancel, retry, re-index, delete embeddings, collection statistics. Mirrors §3a's chunking API shape and auth model. Shipped in Milestone 6; this document wasn't in that milestone's required-updates list, so it's captured here alongside Milestone 7's changes instead of retroactively editing a frozen prior version. |

## 0e. Changelog (v1.4 → v1.5, Milestone 5)

| Change | Detail |
|-----|--------|
| Chunking API implemented | New §3a `/chunking/jobs` endpoints — submit an already-completed/degraded OCR job for chunking, poll status/result, list history, cancel, retry. Mirrors §3 OCR API's shape and auth model exactly (owner-scoped by default, `chunking:jobs:view_any` elevated-read exception). |
| Response includes full chunk detail on `GET` | `chunks[]` in the job-detail response carries `sequence_number`/`document_sequence`, provider-agnostic `estimated_tokens`/`estimated_words`/`estimated_characters`, and a nested `metadata` object (subject/chapter/topic/section/heading_level/page_start/page_end/chunk_type/.../processing_version/source_engine). |

## 0d. Changelog (v1.3 → v1.4, Milestone 4)

| Change | Detail |
|-----|--------|
| OCR API implemented | §3's `/ocr/jobs` endpoints are real (previously a stub); adds `GET /ocr/jobs` (history, paginated, owner-scoped) and `POST /ocr/jobs/{job_id}/retry` (not in the original sketch) — the Dead Letter Queue replay action for a `failed`/`degraded` job. |
| `hint_subject` confirmed, response shape extended | The response now includes `pages_total`/`pages_completed` (progress tracking while `processing`), `warnings`, `retry_count`, and `is_cancelled`, beyond the original abbreviated example schema. |
| New signed-file route | `GET /files/{token}` (not under `/ocr`) — serves object-storage content via a short-lived HMAC-signed token when the local storage backend is active; the S3 backend serves its own presigned URLs directly, never through this route. |

## 0c. Changelog (v1.2 → v1.3, Milestone 3)

| Change | Detail |
|-----|--------|
| AI Platform admin API implemented | §11 gains real shapes for `/admin/models` (POST/GET, plus `/admin/models/{model_id}/versions` POST/GET and `.../promote` PUT) and `/admin/prompts` (the same shape, `/admin/prompts/{template_id}/versions`) — previously only referenced by `AI_PLATFORM.md`, never enumerated as endpoints. |
| Feature Flags admin API implemented | §11's `/admin/flags` GET/PUT is now real: `GET /admin/flags` (list), `GET /admin/flags/{flag_key}` (detail — an addition beyond the original stub, for parity with every other resource's list+detail pair), `PUT /admin/flags/{flag_key}` (upsert), `PUT`/`DELETE /admin/flags/{flag_key}/assignments/{targeting_key}` (per-targeting-key overrides — not previously enumerated at all). |
| New permissions | `Permission.AI_PLATFORM_MANAGE` (`ai_platform:registry:manage`) and `Permission.FEATURE_FLAGS_MANAGE` (`feature_flags:manage`), both granted to `platform_admin`, gate every endpoint in this changelog entry. |

## 0b. Changelog (v1.1 → v1.2, Milestone 2)

| Change | Detail |
|-----|--------|
| Authentication API implemented | §2 filled in with real request/response shapes, error codes, and rate-limit behavior matching the shipped code — was previously a stub. |
| Session management added | §2a: `GET/DELETE /auth/sessions...` — not previously enumerated at all. |
| Email verification / password reset added | §2d — not previously enumerated. |
| Role assignment added | §2e: `PUT /admin/users/{id}/roles` — previously implied by the Admin API's existence but never detailed. |
| 401 vs 403 clarified | Every `AUTHENTICATION`-class error in this section is `401` (no/invalid/expired credential); `AUTHORIZATION`-class (`INSUFFICIENT_PERMISSION`) is `403` — Milestone 1's shared exception hierarchy only had a 403 case until this milestone exposed the gap (see `app/domain/exceptions.py`'s `AuthenticationError` addition). |

## 0. Changelog (v1.0 → v1.1)

| Fix | Change |
|-----|--------|
| Sync/async contradiction | This spec was already async-shaped (§3/§4 used `202`/`201` + poll); it is now explicitly declared the **canonical** contract, matching ARCHITECTURE.md §7. |
| Missing streaming | Added `GET /questions/{id}/stream` (SSE) as the primary consumption path for an in-flight answer, with the existing poll endpoint as the documented fallback (§4a). |
| Multi-tenancy | JWT now carries a `tenant_id` claim (nullable); every endpoint's authorization check is tenant-scoped in addition to owner/RBAC checks (§1a). |
| AI platform | Added `/admin/dlq` (Dead Letter Queue inspection) and `/admin/flags` (Feature Flags) under the Admin API (§11). |

## 1. Conventions (apply to every endpoint below)

- **Base path:** `/api/v1` — versioning via URL path segment (see §14).
- **Auth:** Bearer JWT (`Authorization: Bearer <access_token>`) unless marked Public. OAuth2 endpoints are the exception that issue the JWT.
- **Headers (required on all requests):**
  - `Authorization: Bearer <token>` (where applicable)
  - `X-Correlation-Id: <uuid>` (client-supplied or server-generated if absent; echoed in response and logs)
  - `Content-Type: application/json` (or `multipart/form-data` for uploads)
  - `Idempotency-Key: <uuid>` (required on all POST endpoints that create a resource with side effects, e.g., question submission, feedback, ingestion)
- **Canonical flow:** every mutating "generate something" endpoint (OCR, question answering) is **asynchronous**: the initial call returns immediately (`202`/`201` with a `status` field) and the result is retrieved either via SSE stream or polling (§4a). No endpoint in this spec blocks a client connection for the duration of an OCR/RAG/LLM pipeline run — see ARCHITECTURE.md §7 for the authoritative rationale.
- **Response envelope (success):**
  ```json
  { "data": { }, "meta": { "correlation_id": "...", "request_id": "..." } }
  ```
- **Response envelope (error):**
  ```json
  { "error": { "code": "STRING_CODE", "message": "human readable", "details": [ ], "correlation_id": "..." } }
  ```
- **Standard status codes:** `200` OK, `201` Created, `202` Accepted (async), `204` No Content, `400` Validation, `401` Unauthenticated, `403` Unauthorized, `404` Not Found, `409` Conflict/Idempotency replay mismatch, `422` Semantic validation, `429` Rate Limited, `500` Internal, `503` Upstream Unavailable.
- **Pagination:** cursor-based — query params `limit` (default 20, max 100), `cursor` (opaque token); response `meta.next_cursor`.
- **Filtering/Sorting:** `filter[<field>]=<value>` query params; `sort=field,-field2` (prefix `-` for descending).
- **Rate limits:** enforced per user/tenant/IP tier; every response includes `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- **Audit logging:** every mutating endpoint under `/admin` writes an `audit_logs` row (actor, action, target, correlation ID).

## 1a. Tenancy & Authorization Model

- The JWT access token carries a `tenant_id` claim, which is `null` for direct-consumer (non-institutional) users and set to the owning tenant's UUID for institutional users (DATABASE.md §0/§2).
- Every resource-fetching endpoint applies, in order: (1) RBAC role check, (2) ABAC ownership check (`resource.user_id == principal.user_id`), (3) tenant scope check (`resource.tenant_id == principal.tenant_id` or the resource is tenant-null/shared). A request that passes RBAC/ownership but fails the tenant check returns `403 TENANT_SCOPE_VIOLATION`, not `404`, to keep the error semantically honest for admin debugging while still not leaking cross-tenant resource existence to non-admin roles (non-admin roles receive `404` for this case; only `platform_admin`/`support_agent` roles see the more specific `403`).
- `content_admin` and `platform_admin` roles are themselves tenant-scoped by default (an institutional content admin can only manage their own tenant's documents/users); a separate `super_admin` role (platform-operator only, not sold to customers) is required to act across tenants, and every cross-tenant action it takes is audit-logged with `tenant_id = null` and the target tenant explicit in `audit_logs.metadata`.

## 2. Authentication API

**Status: implemented in Milestone 2** (Identity & Access), except OAuth2, which remains a documented future endpoint — see §2c.

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/auth/register` | POST | Create account (email/password) | Public |
| `/auth/login` | POST | Email/password login → tokens | Public |
| `/auth/oauth/{provider}/start` | GET | Begin OAuth2 flow (google, microsoft) — **not yet implemented** | Public |
| `/auth/oauth/{provider}/callback` | GET | Complete OAuth2 flow → tokens — **not yet implemented** | Public |
| `/auth/refresh` | POST | Exchange refresh token for new access token (rotates it) | Refresh token |
| `/auth/logout` | POST | Revoke the refresh token's session | Public (holder-of-token) |
| `/auth/me` | GET | Current principal + roles/permissions | Bearer |
| `/auth/sessions` | GET | List the caller's active sessions (§2a, new in Milestone 2) | Bearer |
| `/auth/sessions/{session_id}` | DELETE | Revoke one of the caller's sessions | Bearer |
| `/auth/email/verify/resend` | POST | Issue a new email-verification token | Bearer |
| `/auth/email/verify` | POST | Consume an email-verification token | Public |
| `/auth/password/reset-request` | POST | Issue a password-reset token if the email matches an account | Public |
| `/auth/password/reset` | POST | Consume a password-reset token, set a new password | Public |

**POST /auth/register**
- Request: `{ "email": "string", "password": "string", "display_name": "string" }`
- Response `201`: `{ "data": { "user_id": "uuid", "status": "pending_verification" } }`
- Validation: email format (RFC-compliant); password ≥ 12 characters (OWASP ASVS v4 §2.1.1) and must not contain the email's local part. Errors: `409 EMAIL_ALREADY_REGISTERED`, `422 WEAK_PASSWORD`, `422 INVALID_EMAIL`.
- Side effect: an email-verification token is generated and handed to the (currently non-delivering, see SECURITY.md/AI_PLATFORM.md-style scope note in the Milestone 2 design) email adapter — the raw token is never returned by this endpoint.
- Login is permitted before verification; `status` reflects `pending_verification` until `/auth/email/verify` succeeds.

**POST /auth/login**
- Request: `{ "email": "string", "password": "string", "device_label": "string|null" }`
- Response `200`: `{ "data": { "access_token": "jwt", "refresh_token": "opaque", "token_type": "Bearer", "expires_in": 900 } }`
- Validation: email format; password non-empty. Errors: `401 INVALID_CREDENTIALS` (wrong email or password — deliberately identical either way), `401 ACCOUNT_LOCKED` (with a `Retry-After`-equivalent `retry_after_seconds` reflected via `X-RateLimit-Reset`), `429 LOGIN_RATE_LIMITED`.
- Rate limit: 10/min per IP, 5/min per email (SECURITY.md §4), independent of and checked before the account-lockout mechanism (5 consecutive failures locks the account for 15 minutes by default — both thresholds configurable).
- Every attempt (success or failure) is audit-logged (SECURITY.md §7).

**POST /auth/refresh**
- Request: `{ "refresh_token": "opaque" }`
- Response `200`: same shape as login — a **new** refresh token is issued and the presented one is revoked (rotation, SECURITY.md §1).
- Errors: `401 INVALID_REFRESH_TOKEN` (unknown/expired/already-revoked-and-not-a-replay), `401 TOKEN_REUSE_DETECTED` (the presented token was already revoked — the entire session is killed as a breach response, not just this request rejected).

**POST /auth/logout**
- Request: `{ "refresh_token": "opaque" }`
- Response `204`. Idempotent: logging out with an already-invalid token is a no-op, not an error — the caller's desired end state (logged out) is already true.

## 2a. Session Management (new in Milestone 2)

**GET /auth/sessions**
- Response `200`: `{ "data": [{ "id": "uuid", "device_label": "string|null", "ip_address": "string|null", "created_at": "...", "last_seen_at": "...", "is_current": true }] }` — every non-revoked session for the caller, most-recently-active first.

**DELETE /auth/sessions/{session_id}**
- Response `204`. Revokes the session's refresh tokens and pushes it onto the Redis revocation denylist (§2b) — any outstanding access token for that session stops working immediately, not after its natural expiry.
- A session that doesn't exist *or* belongs to another user both return `404 SESSION_NOT_FOUND` — never disclosing which case applies.

## 2b. Immediate Session Revocation (mechanism note)

Access tokens are short-lived (15 minutes) but revocation must take effect immediately, not at natural expiry — logout, session revocation, and refresh-token-reuse detection all push the affected `session_id` onto a Redis key (`auth:session:{session_id}:revoked`, TTL = access-token max lifetime, DATABASE.md §10) that every authenticated request checks. This is a cache in front of the PostgreSQL source of truth (`sessions.revoked_at`), not the source of truth itself.

## 2c. Not Yet Implemented

- OAuth2 (`/auth/oauth/{provider}/start`, `/auth/oauth/{provider}/callback`) — endpoints remain documented as the intended shape; no business module implements them yet.
- MFA/TOTP (SECURITY.md §1 mentions this as opt-in for privileged roles) — not built in Milestone 2.
- Tenant-provisioning / admin tenant CRUD — `tenants` exists as a table (DATABASE.md §2) but registration always creates `tenant_id = NULL` (direct-consumer) users; no endpoint creates or manages a tenant yet.

## 2d. Password Reset & Email Verification

**POST /auth/password/reset-request**
- Request: `{ "email": "string" }`
- Response `200`: `{ "data": { "message": "If the request is valid, it has been processed." } }` — **always** this response, whether or not the email matches an account, to avoid disclosing account existence (SECURITY.md).

**POST /auth/password/reset**
- Request: `{ "token": "opaque", "new_password": "string" }`
- Response `204`. Errors: `422 INVALID_TOKEN` (unknown/expired/already-used), `422 WEAK_PASSWORD`.
- Side effect: every existing session for the account is revoked — a password reset is frequently a response to suspected compromise, so old sessions must not survive it.

**POST /auth/email/verify/resend**
- Response `202`. Requires authentication (the caller must already be logged in as the account being verified).

**POST /auth/email/verify**
- Request: `{ "token": "opaque" }`
- Response `204`. Errors: `422 INVALID_TOKEN`. Single-use — a second attempt with the same token also returns `422 INVALID_TOKEN`.

## 2e. Role Assignment (Admin API addition)

**PUT /admin/users/{user_id}/roles**
- Request: `{ "role_name": "string" }`
- Response `204`. Requires the `iam:roles:manage` permission (granted to `platform_admin` by default, SECURITY.md §2). Errors: `403 INSUFFICIENT_PERMISSION`, `404 ROLE_NOT_FOUND`, `404 USER_NOT_FOUND`.
- No bootstrap endpoint creates the first `platform_admin` — that is an operational (ops-run, database-level) task, out of scope for the API surface, consistent with most IAM systems' "break glass" first-admin provisioning.

## 3. OCR API (implemented, Milestone 4)

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/ocr/jobs` | POST | Submit an image/PDF for OCR (multipart upload) | Bearer |
| `/ocr/jobs/{job_id}` | GET | Poll OCR job status/result | Bearer (owner or `ocr:jobs:view_any`) |
| `/ocr/jobs` | GET | List the caller's own OCR job history (paginated) | Bearer |
| `/ocr/jobs/{job_id}` | DELETE | Cancel a still-`queued` OCR job | Bearer (owner) |
| `/ocr/jobs/{job_id}/retry` | POST | Retry a `failed`/`degraded` job (Dead Letter Queue replay) | Bearer (owner) |

Standalone OCR (this section) is for OCR-only use cases; the common path is submitting an image directly to `POST /questions` (§4), where OCR runs as an in-process step of that job rather than a separate client round trip (ARCHITECTURE.md §9) — that integration is a later milestone (Question Orchestration doesn't exist yet), so `ocr_jobs.question_id` is currently always `null`. Standalone OCR jobs follow the same async poll/no-stream pattern below (SSE is not offered for OCR-only jobs since there's no token stream to show — only a single completion event).

**POST /ocr/jobs**
- Request: `multipart/form-data` — `file` (PNG/JPEG/WEBP/BMP/TIFF/PDF, ≤ `OCR_MAX_UPLOAD_SIZE_MB`, default 15MB), `hint_subject` (optional string)
- Response `202`:
  ```json
  { "data": { "id": "uuid", "status": "queued", "source_file_type": "png",
      "source_file_size_bytes": 45210, "hint_subject": "algebra",
      "overall_confidence": null, "language_detected": null,
      "engine_used": [], "warnings": [], "retry_count": 0,
      "pages_total": null, "pages_completed": 0, "is_cancelled": false,
      "created_at": "...", "updated_at": "...", "completed_at": null } }
  ```
- A re-submission of byte-identical content (same SHA-256) by the **same** user short-circuits to their own prior `completed`/`degraded` job rather than re-running inference (`OCR_DESIGN.md` §10) — never another user's job, even if the content is byte-identical (e.g. a shared textbook page).
- Errors: `422 UNSUPPORTED_FILE_TYPE`, `422 FILE_TOO_LARGE`, `422 MALWARE_DETECTED`, `429` (rate limited, `OCR_RATE_LIMIT_PER_USER_PER_MINUTE`, default 30/min).

**GET /ocr/jobs/{job_id}**
- Response `200`: `{ "data": { "job": { ...same shape as above, "status" one of queued|processing|completed|degraded|failed... }, "full_text": "string|null", "regions": [{"id": "uuid", "page_number": 1, "region_type": "paragraph|heading|equation|table|diagram|figure|printed_text|handwriting", "text": "string|null", "bounding_box": [0.0,0.0,1.0,1.0], "confidence": 0.94, "reading_order": 0, "engine_used": "tesseract"}] } }`
- `full_text`/`regions` are populated once `status` is `completed` or `degraded`; empty/`null` otherwise.
- Errors: `404 OCR_JOB_NOT_FOUND` (unknown job, or belongs to another user without `ocr:jobs:view_any`).

**DELETE /ocr/jobs/{job_id}**
- Response `204`. Errors: `404 OCR_JOB_NOT_FOUND`, `409 OCR_JOB_NOT_CANCELLABLE` (job has already left `queued`).

**POST /ocr/jobs/{job_id}/retry**
- Response `200`: the job resource, reset to `status: "queued"`, `retry_count: 0`. Errors: `404 OCR_JOB_NOT_FOUND`, `409 OCR_JOB_NOT_RETRYABLE` (job isn't `failed`/`degraded`).

## 3a. Chunking API (implemented, Milestone 5)

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/chunking/jobs` | POST | Submit a completed/degraded OCR job's output for chunking | Bearer |
| `/chunking/jobs/{job_id}` | GET | Poll processing job status/result (with chunks) | Bearer (owner or `chunking:jobs:view_any`) |
| `/chunking/jobs` | GET | List the caller's own processing job history (paginated) | Bearer |
| `/chunking/jobs/{job_id}` | DELETE | Cancel a still-`queued` processing job | Bearer (owner) |
| `/chunking/jobs/{job_id}/retry` | POST | Retry a `failed`/`degraded` job (Dead Letter Queue replay) | Bearer (owner) |

Chunking always runs against an OCR job's output (§3) — there is no direct-upload path here. The source OCR job must already be `completed` or `degraded` at submission time (`422 SOURCE_NOT_READY` otherwise); ownership of the OCR job is checked by replaying the caller as the actor against OCR's own `GET /ocr/jobs/{job_id}` authorization rule, so a caller can only chunk OCR jobs they could otherwise read themselves.

**POST /chunking/jobs**
- Request: `{ "ocr_job_id": "uuid", "document_id": "uuid|null", "chunking_strategy": "recursive|sliding_window|semantic" }` (`chunking_strategy` defaults to `"recursive"`)
- Response `202`:
  ```json
  { "data": { "id": "uuid", "ocr_job_id": "uuid", "document_id": null,
      "status": "queued", "chunking_strategy": "recursive", "retry_count": 0,
      "error_message": null, "chunks_created": 0,
      "created_at": "...", "updated_at": "...", "completed_at": null } }
  ```
- Errors: `404 OCR_JOB_NOT_FOUND` (unknown OCR job, or belongs to another user), `422 SOURCE_NOT_READY` (OCR job hasn't reached a chunkable terminal state), `429` (rate limited, `CHUNKING_RATE_LIMIT_PER_USER_PER_MINUTE`, default 30/min).

**GET /chunking/jobs/{job_id}**
- Response `200`: `{ "data": { "job": { ...same shape as above, "status" one of queued|processing|completed|degraded|failed... }, "chunks": [{"id": "uuid", "parent_chunk_id": "uuid|null", "sequence_number": 0, "document_sequence": 0, "content": "string", "content_hash": "sha256-hex", "estimated_tokens": 42, "estimated_words": 30, "estimated_characters": 168, "metadata": {"subject": null, "chapter": null, "topic": null, "section": null, "heading_level": null, "page_start": 1, "page_end": 1, "chunk_type": "paragraph", "language": null, "difficulty": null, "curriculum": null, "board": null, "grade": null, "source": "ocr", "version": 1, "processing_version": 1, "source_engine": "tesseract", "processing_timestamp": "..."}}] } }`
- `chunks` is populated once `status` is `completed` or `degraded`; empty otherwise.
- Errors: `404 PROCESSING_JOB_NOT_FOUND` (unknown job, or belongs to another user without `chunking:jobs:view_any`).

**DELETE /chunking/jobs/{job_id}**
- Response `204`. Errors: `404 PROCESSING_JOB_NOT_FOUND`, `409 PROCESSING_JOB_NOT_CANCELLABLE` (job has already left `queued`).

**POST /chunking/jobs/{job_id}/retry**
- Response `200`: the job resource, reset to `status: "queued"`, `retry_count: 0`. Errors: `404 PROCESSING_JOB_NOT_FOUND`, `409 PROCESSING_JOB_NOT_RETRYABLE` (job isn't `failed`/`degraded`).

## 3b. Embedding API (implemented, Milestone 6)

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/embeddings/jobs` | POST | Index a completed/degraded chunking job's chunks | Bearer |
| `/embeddings/jobs/{job_id}` | GET | Poll embedding job status/result | Bearer (owner or `embedding:jobs:view_any`) |
| `/embeddings/jobs` | GET | List the caller's own embedding job history (paginated) | Bearer |
| `/embeddings/jobs/{job_id}` | DELETE | Cancel a still-`queued` embedding job | Bearer (owner) |
| `/embeddings/jobs/{job_id}/retry` | POST | Retry a `failed`/`degraded` job (Dead Letter Queue replay) | Bearer (owner) |
| `/embeddings/reindex` | POST | Force re-embedding of a processing job's chunks under a (usually newly-active) version | Bearer |
| `/embeddings/delete` | POST | Delete every embedding for a processing job, across every version | Bearer |
| `/embeddings/collections/stats` | GET | Real Qdrant collection statistics for a given (or the active) embedding version | Bearer |

**POST /embeddings/jobs**
- Request: `{ "processing_job_id": "uuid", "embedding_version_id": "uuid|null" }` (`embedding_version_id` defaults to the currently-active version, bootstrapped from `EMBEDDING_DEFAULT_PROVIDER` on first use)
- Response `202`: `{ "data": { "id": "uuid", "processing_job_id": "uuid", "embedding_version_id": "uuid", "status": "queued", "total_chunks": 0, "embedded_count": 0, "skipped_count": 0, "retry_count": 0, "error_message": null, "created_at": "...", "updated_at": "...", "completed_at": null } }`
- Errors: `404 PROCESSING_JOB_NOT_FOUND`, `422 SOURCE_NOT_READY` (chunking job hasn't reached a completed/degraded state), `429` (rate limited, `EMBEDDING_RATE_LIMIT_PER_USER_PER_MINUTE`, default 30/min).

**GET /embeddings/jobs/{job_id}**
- Response `200`: the job resource (same shape as the submit response), `status` one of `queued|processing|completed|degraded|failed`.
- Errors: `404 EMBEDDING_JOB_NOT_FOUND` (unknown job, or belongs to another user without `embedding:jobs:view_any`).

**DELETE /embeddings/jobs/{job_id}**
- Response `204`. Errors: `404 EMBEDDING_JOB_NOT_FOUND`, `409 EMBEDDING_JOB_NOT_CANCELLABLE`.

**POST /embeddings/jobs/{job_id}/retry**
- Response `200`: the job resource, reset to `status: "queued"`, `retry_count: 0`. Errors: `404 EMBEDDING_JOB_NOT_FOUND`, `409 EMBEDDING_JOB_NOT_RETRYABLE`.

**POST /embeddings/reindex**
- Request: `{ "processing_job_id": "uuid", "embedding_version_id": "uuid|null" }`
- Response `202`: a new embedding job resource. Deletes any existing embeddings for the target version first (real Qdrant point deletion + Postgres row deletion), so `(chunk_id, embedding_version_id)` incremental-indexing dedup doesn't skip every chunk.

**POST /embeddings/delete**
- Request: `{ "processing_job_id": "uuid" }`
- Response `200`: `{ "data": { "deleted_count": 12 } }` — removes every embedding for the job across every version it was ever indexed under (real Qdrant point deletion per collection + Postgres row deletion).

**GET /embeddings/collections/stats**
- Query: `embedding_version_id` (optional, defaults to the active version)
- Response `200`: `{ "data": { "embedding_version_id": "uuid", "collection_name": "chunks_v...", "provider": "hashing", "model_name": "hashing-trick-v1", "dimension": 384, "points_count": 120, "vectors_count": 120, "status": "green" } }` — `points_count`/`vectors_count`/`status` are `null` if the collection hasn't been created yet (no embedding job has run under that version).

## 3c. Retrieval API (implemented, Milestone 7)

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/retrieval/search` | POST | Hybrid (dense+sparse) search — raw ranked results | Bearer |
| `/retrieval/context` | POST | Hybrid search + context assembly (dedup, parent-child merge, token-budget compression) | Bearer |
| `/retrieval/debug/{search_query_id}` | GET | Full pipeline transparency for a previously-executed search | Bearer (owner or `retrieval:debug:view_any`) |
| `/retrieval/stats` | GET | Aggregate retrieval metrics over a trailing time window | Bearer |

Unlike every prior module, retrieval is **synchronous** — a search is answered within one request, no `202`/job-polling shape. Every call to `/search` or `/context` persists one `search_queries` row and one `retrieval_logs` row, retrievable later via `/retrieval/debug/{search_query_id}`. Do **not** expect answer generation, citations, or conversation memory from this API — this milestone returns retrieved chunks/context only (design explanation's explicit "Do NOT" list).

**POST /retrieval/search**
- Request: `{ "query_text": "string", "filters": { "subject": null, "chapter": null, "topic": null, "grade": null, "language": null, "processing_job_id": null, "version": null }, "top_k": 10 }`
- Response `200`: `{ "data": { "search_query_id": "uuid", "results": [{"chunk_id": "uuid", "processing_job_id": "uuid", "content": "string", "score": 0.83, "chunk_type": "paragraph", "chapter": null, "section": null}], "confidence_score": 0.83, "cache_hit": false, "latency_ms": 42 } }`
- Errors: `429` (rate limited, `RETRIEVAL_RATE_LIMIT_PER_USER_PER_MINUTE`, default 60/min).

**POST /retrieval/context**
- Request: same shape as `/search` plus `"token_budget": 3000`
- Response `200`: `{ "data": { "search_query_id": "uuid", "blocks": [{"content": "string", "chunk_ids": ["uuid"], "score": 0.83, "chunk_type": "paragraph", "chapter": null, "section": null}], "confidence_score": 0.83, "total_estimated_tokens": 512, "cache_hit": false, "latency_ms": 55 } }` — `blocks` are already deduplicated, parent-child-merged, and truncated to `token_budget`.

**GET /retrieval/debug/{search_query_id}**
- Response `200`: `{ "data": { "search_query_id": "uuid", "query_text": "string", "filters": {...}, "top_k": 10, "embedding_version_id": "uuid|null", "dense_result_count": 20, "sparse_result_count": 15, "fused_result_count": 28, "final_result_count": 10, "confidence_score": 0.83, "cache_hit": false, "latency_ms": 42, "result_chunk_ids": ["uuid"] } }`
- Errors: `404 SEARCH_QUERY_NOT_FOUND` (unknown search, or belongs to another user without `retrieval:debug:view_any`).

**GET /retrieval/stats**
- Query: `since_hours` (optional, default 24)
- Response `200`: `{ "data": { "total_searches": 142, "cache_hit_count": 38, "cache_hit_rate": 0.27, "average_latency_ms": 61.4, "average_confidence_score": 0.71 } }`

## 4. Question API (Milestone 12 — implemented, shape corrected from the original design below)

`app.modules.questions` shipped a **synchronous Ask Doubt + poll-triggered upload** shape, not the original async-job-plus-SSE-stream design this section originally specified. Corrections, not silent substitutions:

| Original design | What shipped | Why |
|---|---|---|
| `POST /questions` — one endpoint, `text` and/or `ocr_job_id`, always `202` | `POST /questions/ask` (text — synchronous, returns the full answer inline) and `POST /questions/upload/image` / `POST /questions/upload/pdf` (uploads — `202`, async) as three distinct endpoints | Text questions run retrieval+memory+generation in well under a request timeout in practice, so forcing every text question through an async job/poll/stream cycle would add latency and client complexity with no benefit; uploads (which wait on OCR) keep the async shape the original design correctly anticipated. |
| `GET /questions/{id}/stream` (SSE) | Not implemented | `llm_gateway.StreamCompletionUseCase` (Milestone 9) exists but isn't wired into `GenerateAnswerUseCase` yet — a real, documented future extension (`RAG_DESIGN.md` §0d), not built this milestone since Ask Doubt's synchronous path made it non-blocking for the MVP. |
| `POST /questions/{id}/regenerate` | Not implemented | No named requirement in this milestone's brief; a real future extension behind the same `QuestionAnsweringService` seam. |

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/questions/ask` | POST | Ask a text doubt; returns the full generated answer synchronously | Bearer |
| `/questions/upload/image` | POST | Upload an image; creates a `processing_ocr` question, `202` | Bearer |
| `/questions/upload/pdf` | POST | Upload a PDF; creates a `processing_ocr` question, `202` | Bearer |
| `/questions/{id}` | GET | Poll a question; lazily advances OCR → generation on each call for upload-sourced questions | Bearer (owner) |
| `/questions` | GET | Conversation History — the caller's own questions, paginated | Bearer (owner) |
| `/questions/search` | GET | Question Search — substring match over the caller's own questions | Bearer (owner) |
| `/questions/{id}/bookmark` | PUT | Bookmarks — toggle | Bearer (owner) |
| `/questions/{id}/favorite` | PUT | Favorites — toggle | Bearer (owner) |
| `/questions/{id}/feedback` | POST | Feedback — up/down/neutral + optional comment | Bearer (owner) |

**POST /questions/ask**
- Request: `{ "conversation_id": "uuid", "question_text": "string", "notify_webhook_url": "string|null" }`
- Response `200`: `{ "data": { "question": {...}, "answer_text": "string", "formatted_markdown": "string", "citations": [...], "confidence_score": 0.9, "grounding_score": 0.8 } }`
- Errors: `422 EMPTY_QUESTION_TEXT`; `503 ALL_PROVIDERS_UNAVAILABLE` (the Multi-LLM Gateway exhausted every candidate — a real upstream failure, not a stub); `404 PROMPT_TEMPLATE_NOT_FOUND` / `404 NO_ROUTING_CANDIDATE` if the platform has no active QA prompt/model configured yet.
- Rate limit: `questions_rate_limit_per_user_per_minute` (default 15/min), same `RateLimiterPort` every prior module's submission endpoint uses.

## 4a. Streaming & Polling (applies to Questions and OCR Jobs)

Both async-job resource families in this API (`/ocr/jobs/{id}`, `/questions/{id}`) support two equivalent consumption paths for the same underlying job state — see ARCHITECTURE.md §7a for the full rationale.

**GET /questions/{id}/stream** (Server-Sent Events, primary path)
- Response: `Content-Type: text/event-stream`, one event per SSE frame:
  ```
  event: token
  data: {"delta": "The first step is to..."}

  event: citation
  data: {"citations": [{"citation_id": "uuid", "source_title": "..."}]}

  event: diagram
  data: {"diagram_id": "uuid", "url": "https://cdn.../diagrams/..."}

  event: done
  data: {"answer_id": "uuid", "status": "completed"}
  ```
- On error, a single terminal `event: error` frame is sent using the standard error envelope (§1), then the connection closes.
- Reconnection: clients supply `Last-Event-ID` on reconnect; the server replays buffered events after that ID from a short-lived Redis-backed event log (ARCHITECTURE.md §7a). If the ID is unknown/expired, the server immediately sends the current `status` as if freshly connected.
- Requires the `Idempotency-Key`-free `GET` semantics of a read; no request body.

**GET /questions/{id}** (polling, fallback path)
- Response `200` while in progress: `{ "data": { "question_id": "uuid", "answer_id": "uuid", "status": "processing" } }`
- Response `200` once complete: `{ "data": { "question_id": "uuid", "answer_id": "uuid", "status": "completed", "content": "string", "citations": [...], "diagram": {...} | null } }`
- Recommended client poll interval: 1-2s with jitter; clients are expected to prefer `/stream` when their runtime supports it and fall back to polling only on SSE connection failure.

## 5. RAG / Knowledge API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/knowledge/search` | GET | Ad-hoc retrieval preview (debug/admin tool) | Bearer (admin/content-admin) |
| `/knowledge/documents` | GET | List ingested documents | Bearer (content-admin) |
| `/knowledge/documents` | POST | Ingest a new document | Bearer (content-admin) |
| `/knowledge/documents/{id}` | GET | Document detail + version history | Bearer (content-admin) |
| `/knowledge/documents/{id}` | DELETE | Retire a document (soft) | Bearer (content-admin) |

**GET /knowledge/search**
- Query: `q` (required), `subject`, `grade_level`, `limit`
- Response `200`: `{ "data": [{"chunk_id":"uuid","score":0.87,"content":"...","source_title":"..."}] }`

## 6. Diagram API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/diagrams/{id}` | GET | Retrieve a generated diagram (metadata + URL) | Bearer (owner of parent answer) |
| `/answers/{answer_id}/diagrams` | POST | Request diagram generation for an existing answer | Bearer (owner) |

## 7. Citation API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/answers/{answer_id}/citations` | GET | List citations for an answer | Bearer (owner) |
| `/citations/{id}` | GET | Resolve a single citation to source detail | Bearer |

## 8. Memory API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/memory` | GET | List durable long-term memory items for current user | Bearer |
| `/memory/{id}` | DELETE | Delete a specific memory item (GDPR/user control) | Bearer (owner) |
| `/memory` | DELETE | Erase all long-term memory for current user | Bearer (owner) |

## 9. Feedback API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/answers/{answer_id}/feedback` | POST | Submit thumbs up/down + optional comment | Bearer (owner) |
| `/answers/{answer_id}/feedback` | GET | Retrieve feedback already given | Bearer (owner) |

**POST /answers/{answer_id}/feedback**
- Request: `{ "sentiment": "up|down|neutral", "comment": "string|null" }`
- Response `201`: `{ "data": { "feedback_id": "uuid" } }`
- Idempotency: one feedback record per `(answer_id, user_id)` — repeat calls update, not duplicate.

## 10. History API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/conversations` | GET | List user's conversations (paginated) | Bearer (owner) |
| `/conversations/{id}` | GET | Retrieve full conversation transcript | Bearer (owner or support, read-only) |
| `/conversations/{id}` | DELETE | Delete a conversation (soft, then purged) | Bearer (owner) |

## 11. Admin API

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/admin/users` | GET | List users, paginated, tenant-scoped (Milestone 12 — implemented) | Bearer (`iam:roles:manage`) |
| `/admin/users/{id}/roles` | PUT | Assign roles to a user | Bearer (`iam:roles:manage`) |
| `/admin/roles` | GET | List every seeded role and its permissions (Milestone 12 — implemented) | Bearer (`iam:roles:manage`) |
| `/admin/users/{id}/quota` | PUT | Set usage quota/tier | Bearer (platform-admin) |
| `/admin/audit-logs` | GET | Query audit log | Bearer (platform-admin) |
| `/admin/providers` | GET/PUT | View/configure LLM provider routing policy | Bearer (platform-admin) |
| `/admin/tenants` | GET/POST | List/create tenants (institutional accounts) | Bearer (super-admin) |
| `/admin/tenants/{id}` | GET/PUT | View/update a tenant's plan, config, retention overrides | Bearer (platform-admin, own tenant only; super-admin for any) |
| `/admin/dlq` | GET | Inspect dead-lettered background jobs — Celery tasks that exhausted `RetryEngine`'s bounded retries (Milestone 13 — implemented) | Bearer (`ai_platform:registry:manage`) |
| `/admin/dlq/{id}/replay` | POST | Re-enqueue a dead-lettered job through the same `QueuePort` its original task used (Milestone 13 — implemented) | Bearer (`ai_platform:registry:manage`) |
| `/admin/models` | GET/POST | List / register a Model Registry entry (`AI_PLATFORM.md` §1) | Bearer (`ai_platform:registry:manage`) |
| `/admin/models/{model_id}/versions` | GET/POST | List / register a model version | Bearer (`ai_platform:registry:manage`) |
| `/admin/models/{model_id}/versions/{version_id}/promote` | PUT | Advance a model version's rollout status | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts` | GET/POST | List / register a Prompt Registry template (`AI_PLATFORM.md` §2) | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}` | PUT/DELETE | Update a template's description/category/capability tags; delete a template (rejected if it has an `active` version) | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}/versions` | GET/POST | List / register a prompt version | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}/versions/{version_id}/promote` | PUT | Advance a prompt version's rollout status | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}/versions/{version_id}/approve` | PUT | Approve a version for `active` promotion (Milestone 10) | Bearer (`ai_platform:prompts:approve`) |
| `/admin/prompts/{template_id}/versions/{version_id}/reject` | PUT | Reject a version, blocking `active` promotion (Milestone 10) | Bearer (`ai_platform:prompts:approve`) |
| `/admin/prompts/{template_id}/versions/{version_id}/rollback` | POST | Reactivate a `deprecated` version, deprecating the currently-active one (Milestone 10) | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}/versions/{version_id}/preview` | POST | Render a version against supplied/default variable values without persisting (Milestone 10) | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}/versions/{version_id}/diff?against={version_id}` | GET | Unified diff of two versions' template bodies (Milestone 10) | Bearer (`ai_platform:registry:manage`) |
| `/admin/prompts/{template_id}/history` | GET | Structured prompt-specific audit history (Milestone 10) | Bearer (`ai_platform:registry:manage`) |
| `/admin/flags` | GET | List feature flags (ARCHITECTURE.md §14) | Bearer (`feature_flags:manage`) |
| `/admin/flags/{flag_key}` | GET/PUT | View / upsert a feature flag's description and default | Bearer (`feature_flags:manage`) |
| `/admin/flags/{flag_key}/assignments/{targeting_key}` | PUT/DELETE | Set / remove a per-targeting-key override | Bearer (`feature_flags:manage`) |
| `/admin/documents` | GET/POST | List / upload a document (Document Upload + Versioning, Milestone 12) | Bearer (`knowledge_base:documents:manage`) |
| `/admin/documents/{id}` | GET | Poll a document's processing status (lazily advances OCR → chunking on each call, Milestone 12) | Bearer (`knowledge_base:documents:manage`) |
| `/admin/curriculum/nodes` | GET/POST | List / create a Subject/Chapter/Topic node (Milestone 12) | Bearer (`curriculum:taxonomy:manage`) |
| `/admin/curriculum/nodes/{id}` | PUT/DELETE | Update a node; delete (rejected if it has children) (Milestone 12) | Bearer (`curriculum:taxonomy:manage`) |
| `/admin/content-approval/flagged-feedback` | GET | Review queue of `down`-rated question feedback (Milestone 12) | Bearer (`questions:view_any`) |

All `/admin/*` mutations require the `platform-admin` role (RBAC) and are additionally checked against resource-level ABAC policies, including tenant scoping (§1a) — a `platform_admin` acting outside their own tenant requires the `super_admin` role.

**GET `/admin/dlq`**
- Query params: `limit` (default 20), `offset` (default 0).
- Response `200`: an array of dead-letter entries (`task_name`, `payload`, `error_message`, `retry_count`, `status: "pending" | "replayed"`, `replayed_at`, `created_at`), newest-first.

**POST `/admin/dlq/{id}/replay`**
- No request body. Response `200`: the updated entry, `status` now `"replayed"`.
- Errors: `404 DEAD_LETTER_ENTRY_NOT_FOUND`; `409 DEAD_LETTER_ENTRY_ALREADY_REPLAYED` (replay is a one-time action per entry — a failure on the re-enqueued attempt produces a *new* dead-letter entry, it does not reset this one).

**PUT `/admin/models/{model_id}/versions/{version_id}/promote`** / **PUT `/admin/prompts/{template_id}/versions/{version_id}/promote`**
- Request: `{ "target_status": "shadow" | "canary" | "active" | "deprecated" }`
- Response `200`: the updated version resource.
- Errors: `409 ILLEGAL_ROLLOUT_TRANSITION` (not a legal forward move in the `shadow → canary → {active, deprecated}` / `active → deprecated` lifecycle); prompt versions additionally: `409 PROMPT_VERSION_ALREADY_ACTIVE` if another version of the same template is already `active` (model versions have no such restriction — multiple active versions are expected for Multi-LLM Gateway routing/failover, `AI_PLATFORM.md` §0c).

**PUT `/admin/prompts/{template_id}/versions/{version_id}/approve`** / **PUT `.../reject`**
- No request body. Response `200`: the updated version resource with `approval_status` set to `approved`/`rejected` and `approved_by`/`approved_at` populated.
- Errors: `409 PROMPT_VERSION_ALREADY_DECIDED` (approval/rejection is a one-time decision — a version already `approved` or `rejected` cannot be re-decided); `403 INSUFFICIENT_PERMISSION` if the caller lacks `ai_platform:prompts:approve` (a narrower permission than `ai_platform:registry:manage` — deliberately separates "who can edit prompts" from "who can approve them for production").

**POST `/admin/prompts/{template_id}/versions/{version_id}/rollback`**
- No request body. Response `200`: the reactivated version resource (`status: "active"`).
- Errors: `409 PROMPT_VERSION_NOT_ROLLBACKABLE` if the target version isn't currently `deprecated`. A narrow, documented bypass of the normal forward-only rollout graph, scoped only to prompt versions.

**POST `/admin/prompts/{template_id}/versions/{version_id}/preview`**
- Request: `{ "variables": { "name": "World" } }`
- Response `200`: `{ "text": "...", "missing_required": [...], "warnings": [...], "estimated_tokens": 12 }`. Does not persist anything; `missing_required` lists required variables that were neither supplied nor defaulted, `text` is `""` in that case rather than a partially-rendered string.

**GET `/admin/prompts/{template_id}/versions/{version_id}/diff?against={version_id}`**
- Response `200`: `{ "from_label": "v1", "to_label": "v2", "diff": "--- v1\n+++ v2\n..." }` — a stdlib `difflib.unified_diff` of the two versions' template bodies.

**GET `/admin/prompts/{template_id}/history`**
- Response `200`: an array of `prompt_audit` entries (`action`, `actor_id`, `previous_status`, `new_status`, `diff`, `created_at`), ordered newest-first — distinct from the platform-wide `/admin/audit-logs`, scoped to a single template's prompt-specific lifecycle events (version registered, approved, rejected, rolled back, template updated/deleted).

**PUT `/admin/flags/{flag_key}`**
- Request: `{ "description": "string", "default_enabled": false }`
- Response `200`: the flag resource, including its current `assignments`. Upsert semantics — creates the flag if `flag_key` is new, otherwise updates it.

**PUT `/admin/flags/{flag_key}/assignments/{targeting_key}`**
- Request: `{ "enabled": true }`
- Response `200`: the flag resource with the new/updated assignment included. Errors: `404 FEATURE_FLAG_NOT_FOUND`.

## 12. Analytics & Monitoring API (Milestone 12 — implemented)

Every endpoint returns a real, composed query against an existing table — no fabricated numbers (`README.md`'s Milestone 12 section documents which owning module's already-published use case each one reuses). All gated by `ai_platform:registry:manage`; `since_hours` (default 24) windows every time-scoped metric.

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/analytics/questions` | GET | Question Statistics — total questions asked in the window |
| `/analytics/llm-usage` | GET | LLM Usage — request/cache/fallback/error/token counts |
| `/analytics/cost` | GET | Cost Dashboard — total cost, tokens, requests |
| `/analytics/latency` | GET | Latency — LLM and retrieval average latency, side by side |
| `/analytics/ocr-accuracy` | GET | OCR Accuracy — job outcome counts + average confidence |
| `/analytics/embeddings` | GET | Embedding Statistics — active collection's point/vector counts |
| `/analytics/retrieval` | GET | Retrieval Metrics — search count, cache-hit rate, average confidence |
| `/analytics/prompts` | GET | Prompt Metrics — prompt version counts by rollout status |
| `/analytics/memory` | GET | Memory Metrics — memory item counts by type |
| `/analytics/response-quality` | GET | Response Quality — up/down/neutral feedback counts + satisfaction rate |
| `/health/live` | GET | Liveness probe (public) |
| `/health/ready` | GET | Readiness probe — checks DB/Redis/Qdrant connectivity (public) |

## 13. Notifications API (Milestone 12 — implemented)

Real Email (a documented, honest logging stub — the same pattern `identity`'s `LoggingEmailSender` established in Milestone 2) and Webhook (a real HTTP POST via `httpx`) delivery, with a persisted `notification_logs` audit trail. A failed delivery is recorded, not silently dropped.

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/notifications` | GET | A student's own notification delivery history | Bearer (self-service) |

There is deliberately no public "send a notification" endpoint — sending is triggered internally. The first real trigger: `POST /questions/ask` accepts an optional `notify_webhook_url`; if set, a `question_answered` webhook fires once generation completes. `document_ready` and `content_flagged` are reserved event types other modules can trigger through the same `SendNotificationUseCase` seam without a schema change, not yet wired to a caller.

- Delivery: signed payload (`X-Signature` HMAC-SHA256 over body with a per-tenant webhook secret), at-least-once with exponential backoff retry, consumer expected to be idempotent via the included event ID.
- Webhook endpoints are registered/managed via `/admin/webhooks` (CRUD, platform-admin only).

## 14. Versioning Strategy

- URL path versioning (`/api/v1/...`); breaking changes ship as `/api/v2` with both versions live during a deprecation window (minimum 6 months), announced via `Deprecation`/`Sunset` response headers on the outgoing version.
- Additive, backward-compatible changes (new optional fields) do not bump the version.

## 15. Idempotency

- All non-idempotent-by-nature POSTs (question submission, feedback, document ingestion) require `Idempotency-Key`; the server stores the key → response mapping for 24h and replays the original response on retry instead of re-executing the side effect.
- Conflicting reuse of the same key with a different request body returns `409 IDEMPOTENCY_CONFLICT`.

## 16. Correlation IDs & Audit Logging

- `X-Correlation-Id` is propagated across every internal service call (Orchestration → OCR/RAG/LLM/Memory) and included in all structured logs and the response envelope, enabling full request tracing.
- Combined with OpenTelemetry trace IDs for distributed tracing (see ARCHITECTURE.md observability notes).

## 17. OpenAPI / Swagger

- The full machine-readable contract is generated by FastAPI from the Pydantic DTOs and router definitions at `/api/v1/openapi.json`, with interactive docs at `/api/v1/docs` (disabled or auth-gated in production per SECURITY.md).
- Example (abbreviated) OpenAPI fragment for question submission:
  ```yaml
  paths:
    /api/v1/questions:
      post:
        summary: Submit a doubt
        security: [{ bearerAuth: [] }]
        parameters:
          - $ref: '#/components/parameters/IdempotencyKey'
          - $ref: '#/components/parameters/CorrelationId'
        requestBody:
          content:
            application/json:
              schema: { $ref: '#/components/schemas/QuestionCreateRequest' }
        responses:
          '201':
            content:
              application/json:
                schema: { $ref: '#/components/schemas/QuestionCreateResponse' }
          '429': { $ref: '#/components/responses/RateLimited' }
  ```
