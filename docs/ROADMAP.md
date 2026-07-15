# Implementation Roadmap — Milestones 3 through 17
## Study Matrix — AI Doubt Solving Assistant

Version: 1.5.0 · Status: Milestone 7 implemented and frozen — sequencing below superseded by direct product direction, see note
Frozen inputs: `CLAUDE.md`, all of `docs/`, Milestones 0-7 (`app/core`, `app/domain`, `app/application`, `app/infrastructure`, `app/api`, `app/modules/identity`, `app/modules/ai_platform`, `app/modules/feature_flags`, `app/modules/ocr`, `app/modules/chunking`, `app/modules/embedding`, `app/modules/retrieval`)

---

## Sequencing Note (as of Milestone 7)

Milestones 3 through 7 were assigned directly by product direction rather than following this document's original M3-M17 sequence: Milestone 3 shipped as designed here (AI Platform & Feature Flags), Milestone 4 shipped as **OCR Processing Engine** — this roadmap's own M8 — not the M4 (Tenant Management) planned below, Milestone 5 shipped as **Document Processing & Intelligent Chunking Pipeline** (part of this roadmap's own M9's chunking sub-scope), Milestone 6 shipped as **Embedding Generation & Vector Database Indexing** (the remainder of M9's scope — embedding generation and Qdrant writes), and Milestone 7 shipped as **Enterprise Hybrid Retrieval Engine** (this roadmap's own M10, "Knowledge & RAG: Hybrid Retrieval & Re-ranking" — explicitly excluding generation/LangGraph orchestration, which stays a later milestone) — not the M7 (Multi-LLM Gateway) planned below. A separate "Knowledge Base Content Ingestion" milestone (roughly this roadmap's M6/M9 combined, plus a richer taxonomy than either originally specified) was fully designed but **never implemented** — deprioritized in favor of OCR, then progressively superseded by the actual Milestone 5/6/7 chunking, embedding, and retrieval scope. The milestone numbers below are preserved as originally written for their content/dependency reasoning, not as a claim about what will actually ship next or in what order; `backend/README.md`'s "What's Implemented"/"What's Deliberately Not Implemented Yet" sections are the authoritative record of current state.

## Milestone 3 Status: Implemented

Delivered as designed, with one refinement and one cross-cutting fix surfaced during implementation (both explained in `backend/README.md`'s Architecture Review and in the two modules' own `README.md`s):

- **Refinement**: `ModelVersion` (multiple simultaneously-`active` allowed) and `PromptVersion` (at most one `active` per template) turned out to need different "how many active" invariants — not called out at the roadmap-planning stage, documented now in `AI_PLATFORM.md` §0c as the canonical behavior.
- **Cross-cutting fix**: `AuditLogEntry`/`AuditLogRepositoryPort`/`AuditLogRepository` relocated from `app.modules.identity` to the foundation layer (`app.domain`, `app.infrastructure.db`) — required for AI Platform and Feature Flags to satisfy `CODING_STANDARDS.md` §19's audit-logging mandate without violating §3's module-boundary rule. Behavior-preserving (same table, import-paths only), verified against Milestone 2's full regression suite.
- 53 new unit tests, 8 new integration tests (real Postgres/Redis), all of Milestones 1-2's existing 157 tests passing unchanged. `ruff`/`mypy --strict`/OpenAPI/Alembic all clean.

## Milestone 4 Status: Implemented (as "OCR Processing Engine," not this roadmap's original M4)

See `backend/README.md`'s "What's Implemented (Milestone 4 — OCR Processing Engine)" and `app/modules/ocr/README.md` for full detail. Headline points: real OpenCV preprocessing, PaddleOCR/EasyOCR/Tesseract fallback chain (heavy engines optional/lazily-imported, Tesseract always available), `ProcessingStatus.DEGRADED` added to the foundation enum, two new foundation ports (`ObjectStoragePort`, `VirusScanPort`) built now because OCR is their first real consumer, and one real cross-user data-isolation bug found by integration testing and fixed before completion. 67 new unit tests, 9 new integration tests, all of Milestones 1-3's existing 183 tests passing unchanged.

## Milestone 5 Status: Implemented (as "Document Processing & Intelligent Chunking Pipeline," not this roadmap's original M5)

See `backend/README.md`'s "What's Implemented (Milestone 5 — Document Processing & Intelligent Chunking Pipeline)" and `app/modules/chunking/README.md` for full detail. Headline points: content cleaning (header/footer/TOC removal) and structure detection built on top of OCR's own region classifications, three chunking algorithms (recursive/sliding-window/semantic) behind one strategy dispatch point, parent-child chunking expressed as a grouping rather than a fourth algorithm, provider-agnostic token estimation, and a new foundation-level `QueuePort` abstraction (an explicit user-mandated architectural improvement, replacing the module-specific processing-queue port pattern OCR established) with an in-process `BackgroundTasksQueueAdapter` + `TaskRegistry` as today's only implementation. 53 new unit tests, 9 new integration tests, all of Milestones 1-4's existing 250 tests passing unchanged.

## Milestone 6 Status: Implemented (as "Embedding Generation & Vector Database Indexing," not this roadmap's original M6)

See `backend/README.md`'s "What's Implemented (Milestone 6 — Embedding Generation & Vector Database Indexing)" and `app/modules/embedding/README.md` for full detail. Headline points: five embedding providers behind `EmbeddingProviderPort` (`openai`/`gemini`/`sentence_transformers`/`ollama`, real and optional, plus `hashing` — a real feature-hashing algorithm and this deployment's always-available default, the role Tesseract plays for OCR), one Qdrant collection per `embedding_versions` row with an atomic alias swap for zero-downtime version cutover, two-layer duplicate detection (intra-batch and cross-job) plus a Redis embedding cache, checksum/quality-gated vector persistence, and `QueuePort`'s second consumer (proving that Milestone 5's abstraction generalizes). The platform's first module to write real Qdrant collections/points, verified end-to-end against a real Qdrant testcontainer. 51 new unit tests, 11 new integration tests, all of Milestones 1-5's existing 303 tests passing unchanged.

## Milestone 7 Status: Implemented (as "Enterprise Hybrid Retrieval Engine," not this roadmap's original M7)

See `backend/README.md`'s "What's Implemented (Milestone 7 — Enterprise Hybrid Retrieval Engine)" and `app/modules/retrieval/README.md` for full detail. Headline points: hybrid dense (Qdrant)+sparse (real PostgreSQL full-text search, not a dedicated BM25 engine) search fused via Reciprocal Rank Fusion, `ReRankerPort` with a real always-available `LexicalOverlapReRanker` floor and an optional `CrossEncoderReRanker`, context assembly (dedup/parent-child-merge/token-budget compression), a ranked-candidate Redis cache, and the platform's first synchronous, query-time module (no `QueuePort`/worker wiring). Three narrow, published cross-module extensions to already-frozen modules (chunking's `SearchChunksByKeywordUseCase`/`GetChunksByIdsUseCase`, embedding's `EmbedQueryUseCase`) and one real schema change to chunking (a GIN full-text index). 35 new unit tests, 13 new integration tests (including a genuine end-to-end hybrid-search test against real Postgres and real Qdrant), all of Milestones 1-6's existing 354 tests passing unchanged.

Next milestone is pending explicit direction — not assumed to be this document's original M8.

## 1. What's Already Implemented (read, not rebuilt)

| Layer | Status |
|---|---|
| Foundation (Milestone 1) | Clean Architecture skeleton, config, logging, telemetry, metrics, DB/Redis/Qdrant connection layers, health/version endpoints, correlation-ID/security-headers/rate-limit middleware, generic repository/UoW/use-case interfaces. |
| Identity & Access (Milestone 2) | Registration, login, RS256 JWT + rotated opaque refresh tokens with reuse detection, Redis-backed immediate session revocation, RBAC with a permission-hierarchy registry (6 seeded roles), Argon2id + OWASP ASVS password policy, account lockout, login rate limiting, email verification, password reset, full audit logging. 15 API paths, 1 Alembic migration (9 tables), 157 tests (130 unit / 27 integration), CI green. |
| Explicitly deferred from Milestone 2 | OAuth2, MFA/TOTP, tenant CRUD (`tenants` table exists, nothing populates it beyond `NULL`). |
| Everything else in `docs/` | Designed, not built: OCR, RAG/Knowledge, Multi-LLM Gateway, Memory Engine, Diagram Generation, Citation, Question Orchestration, Feedback/History, AI Platform (Model/Prompt Registry, Evaluation Framework), Analytics, Feature Flags, Background Jobs/Scheduler/DLQ, Object Storage. |

## 2. Sequencing Rationale

Three constraints shaped the order below, in priority: **(a)** a milestone never depends on a capability that ships later — verified against the actual call graph each design doc implies (e.g., `ARCHITECTURE.md` §7's request lifecycle: OCR → RAG → Memory → LLM Gateway → Citation → Diagram, in that data-flow order); **(b)** infrastructure a later milestone will assume (Model Registry, async job queue, object storage, an LLM provider connection) ships before its first real consumer, not retrofitted after; **(c)** subject to (a) and (b), the fastest path to the core end-user value loop ("submit a doubt, get a cited answer") is preferred over building peripheral features first.

One consequence of (b): Milestones 3-7 are **infrastructure-only** — no new end-user-visible capability, but each is independently deployable and independently testable on its own terms (a registry you can CRUD and resolve against, a queue you can push a job through end-to-end, a storage adapter you can upload/download through). This is deliberate: it is cheaper to build the async/registry/storage substrate once, correctly, than to ship OCR or RAG synchronously first and refactor them onto real infrastructure later — the latter is exactly the kind of rework "minimize architectural coupling" rules out.

| # | Milestone | Depends on |
|---|---|---|
| 3 | AI Platform & Feature Flag Foundations | M0-2 only |
| 4 | Tenant Management & Institutional Onboarding | M2 (Identity) |
| 5 | Background Jobs Infrastructure | M0-2 only |
| 6 | Object Storage & Signed Upload Infrastructure | M0-2 only |
| 7 | Multi-LLM Gateway (Generation + Embeddings) | M3 |
| 8 | OCR Subsystem | M3, M5, M6 |
| 9 | Knowledge & RAG — Ingestion Pipeline | M3, M5, M6, M7 |
| 10 | Knowledge & RAG — Hybrid Retrieval & Re-ranking | M9 |
| 11 | Memory Engine | M3, M5, M7 |
| 12 | Diagram Generation Service | M3, M6, M7 |
| 13 | Question Orchestration, Answer Generation & Citation | M7, M8, M10, M11, M12 |
| 14 | Feedback & Conversation History | M13 |
| 15 | Evaluation Framework, Hallucination & Safety Metrics | M3, M7, M13 |
| 16 | Analytics & Monitoring Dashboards | M13, M14, M15 |
| 17 | OAuth2 & MFA (Identity completion) | M2 only |

Milestones 4 and 17 have no dependency on the AI pipeline at all and could, in principle, be reordered anywhere after their single prerequisite (Identity) without breaking anything — flagged explicitly at each.

---

## Milestone 3 — AI Platform & Feature Flag Foundations ✅ IMPLEMENTED

**Objective**: Stand up the Model Registry, Prompt Registry, and Feature Flag service `AI_PLATFORM.md` and `ARCHITECTURE.md` §14 specify as prerequisites for every future AI-calling module — the single source of truth for "which model/prompt version is active" and "is this rollout enabled for this caller."

**Business Value**: No direct end-user feature, but de-risks every subsequent AI integration: swapping an LLM provider, upgrading an embedding model, or rolling back a bad prompt becomes a data change, not a code deploy, from day one rather than retrofitted after three modules already hardcode model choices.

**Scope**: `Permission`/`role` model already exists (Identity); this milestone adds `models`, `model_versions`, `prompt_templates`, `prompt_versions`, `feature_flags`, `feature_flag_assignments` tables and the services that resolve against them. No external AI provider calls yet — this module only tracks *metadata* about models/prompts, per `AI_PLATFORM.md` §1/§2's `shadow → canary → active` lifecycle states.

**Files to Create**:
- `app/modules/ai_platform/domain/{entities,enums,exceptions}.py`, `domain/ports/{model_registry_port,prompt_registry_port}.py`
- `app/modules/ai_platform/application/use_cases/{register_model,promote_model,resolve_active_model,register_prompt_version,resolve_prompt}.py`
- `app/modules/ai_platform/infrastructure/{models,repositories,unit_of_work}.py`
- `app/modules/ai_platform/api/{router,schemas,dependencies}.py`
- `app/modules/feature_flags/domain/{entities,ports/feature_flag_repository_port}.py`
- `app/modules/feature_flags/application/use_cases/{evaluate_flag,upsert_flag}.py`
- `app/modules/feature_flags/infrastructure/{models,repositories,redis_feature_flag_adapter}.py` — implements the **already-existing** `app.domain.ports.feature_flag_port.FeatureFlagPort` from Milestone 1
- `app/modules/feature_flags/api/{router,schemas}.py`
- `alembic/versions/0002_ai_platform_and_feature_flags.py`

**Files to Modify**:
- `app/core/container.py` — wire the concrete `FeatureFlagPort` adapter (currently unwired since Milestone 1 defined the port with no implementation)
- `app/api/v1/router.py` — include the two new routers
- `docs/AI_PLATFORM.md`, `docs/ARCHITECTURE.md` §14 — mark implemented, correct any detail drift found during build (do not redesign)

**Database Changes**: `models` (id, name, provider, capability_tags jsonb, cost_per_1k_tokens, status, created_at), `model_versions` (id, model_id FK, version_label, status[shadow|canary|active|deprecated], promoted_at), `prompt_templates` (id, key UK, description), `prompt_versions` (id, template_id FK, version_label, body, required_variables jsonb, status, created_at), `feature_flags` (id, key UK, description, default_enabled), `feature_flag_assignments` (id, flag_id FK, targeting_key, enabled) — all tenant-agnostic (registries are platform-wide, not per-tenant).

**API Changes**: `POST/GET /admin/models`, `PUT /admin/models/{id}/versions/{version_id}/promote`, `POST/GET /admin/prompts`, `PUT /admin/prompts/{id}/versions/{version_id}/promote`, `GET/PUT /admin/flags` (per `API_SPEC.md` §11's already-documented `/admin/flags` stub) — all `platform_admin`-only via `require_permission`.

**Redis Changes**: `flag:{flag_key}` evaluation cache (30s TTL, per `ARCHITECTURE.md` §17) — new key space, first real use of the pattern.

**Qdrant Changes**: None.

**External Services**: None — this milestone is pure metadata/CRUD.

**Acceptance Criteria**: A model/prompt can be registered, promoted through `shadow → canary → active`, and resolved by key; a feature flag can be created, targeted by `user_id`/`tenant_id`, and evaluated with the Redis cache correctly invalidated on update; the pre-existing `FeatureFlagPort` from Milestone 1 has a working concrete adapter for the first time.

**Unit Test Strategy**: Domain entities (version-state-transition rules — can't promote `deprecated → active` directly, etc.) and application use cases against in-memory fakes, matching the Identity module's established pattern; target ≥85% on `domain`+`application` per `CODING_STANDARDS.md` §24.

**Integration Test Strategy**: Real Postgres + Redis via testcontainers (extending `tests/integration/conftest.py`'s existing fixtures) — full HTTP round-trip: register → promote → resolve; flag evaluation cache hit/miss/invalidation against real Redis.

**Performance Considerations**: Flag evaluation must stay off the hot path of every future request — the 30s Redis cache is the mechanism; load-test that a cache hit is a single `GET`, not a join.

**Security Considerations**: All admin endpoints `platform_admin`-only and audit-logged (reusing Identity's `AuditLogRepositoryPort` — first cross-module port reuse, proving the module-boundary pattern holds under a second consumer). Prompt bodies may contain sensitive business logic (grounding instructions) — not exposed via any non-admin endpoint.

**Estimated Complexity**: Medium (new module, but no external I/O and a well-specified state machine).

**Estimated Time**: 3-4 days.

---

## Milestone 4 — Tenant Management & Institutional Onboarding

**Objective**: Close the gap Milestone 2 explicitly deferred — CRUD for the `tenants` table and a real path from "no tenant" to "institutional user," per `DATABASE.md` §0/§2 and `SECURITY.md` §2a's tenant-isolation model.

**Business Value**: Directly unlocks BG-5 (institutional/school sales) — without this, every user is permanently a direct-consumer (`tenant_id = NULL`); no institutional customer can be onboarded.

**Scope**: Tenant CRUD (`super_admin`-only creation, `platform_admin`-scoped-to-own-tenant management), an invitation/assignment flow moving a registered user from `tenant_id = NULL` into a tenant, and `super_admin` as a real, distinct role from `platform_admin` (currently `platform_admin` is the ceiling — `SECURITY.md` §2a's cross-tenant `super_admin` concept isn't implemented). **No dependency on any AI module** — could run in parallel with Milestones 5-12 if resourced separately.

**Files to Create**:
- `app/modules/identity/application/use_cases/{create_tenant,update_tenant,assign_user_to_tenant}.py`
- `app/modules/identity/api/schemas.py` additions (`TenantSchema`, `CreateTenantRequestSchema`) — extends the existing module, not a new one, since `tenants` is Identity-owned per `ARCHITECTURE.md` §3
- `app/modules/identity/infrastructure/models.py` additions (`TenantModel` already exists from Milestone 2's migration — this adds the repository)
- `app/modules/identity/domain/ports/repositories.py` additions (`TenantRepositoryPort`)
- `app/modules/identity/infrastructure/repositories.py` additions (`TenantRepository`)
- `alembic/versions/0003_tenant_management.py`

**Files to Modify**:
- `app/modules/identity/domain/enums.py` — add `RoleName.SUPER_ADMIN`
- `app/modules/identity/domain/services/permissions.py` — add `super_admin` to `ROLE_PERMISSIONS`/`_INHERITS_FROM`, add `iam:tenants:manage` permission
- `app/modules/identity/api/router.py` — new `/admin/tenants` routes (per `API_SPEC.md` §11)
- `app/modules/identity/api/dependencies.py` — tenant-scoping helper already exists (`get_current_tenant_id`); add cross-tenant guard for `super_admin`-only routes
- Migration seed data (role permission set changes)

**Database Changes**: No new tables (`tenants` exists); adds `tenants.data_residency_region` (nullable, `SRS.md` §22), `tenants.retention_policy_override_days` (nullable, `DATABASE.md` §21's tenant-configurable retention).

**API Changes**: `POST/GET/PUT /admin/tenants`, `GET /admin/tenants/{id}` (per `API_SPEC.md` §11, previously stubbed), `PUT /admin/users/{id}/tenant` (assignment).

**Redis Changes**: None.

**Qdrant Changes**: None (tenant filtering on Qdrant payloads was already designed in `DATABASE.md` §11 for the RAG module, not needed until Milestone 9).

**External Services**: None.

**Acceptance Criteria**: A `super_admin` can create a tenant; a `platform_admin` can only manage their own tenant (verified by a 403 test against another tenant's ID, mirroring the existing cross-user session test pattern from Milestone 2); a direct-consumer user can be moved into a tenant and their subsequent JWTs carry the new `tenant_id` claim.

**Unit Test Strategy**: Permission-hierarchy tests extending `test_permissions.py`'s existing pattern for the new `super_admin` role; use-case tests with fakes for tenant CRUD and assignment.

**Integration Test Strategy**: Real Postgres — full HTTP flow: create tenant → assign user → re-login → verify JWT `tenant_id` claim and `/auth/me` response reflect it; cross-tenant access-denial tests.

**Performance Considerations**: Negligible — low-volume admin operations, no hot path involved.

**Security Considerations**: `super_admin` must never be assignable via the existing `PUT /admin/users/{id}/roles` endpoint by a `platform_admin` (privilege escalation) — requires an explicit check that only an existing `super_admin` can grant `super_admin`; add a regression test for exactly this. Tenant reassignment is audit-logged.

**Estimated Complexity**: Small.

**Estimated Time**: 2-3 days.

---

## Milestone 5 — Background Jobs Infrastructure

**Objective**: Implement the Redis Streams-backed job queue, worker pool pattern, Dead Letter Queue, and Scheduler `ARCHITECTURE.md` §13/§13a specify — generic infrastructure with no business logic of its own.

**Business Value**: No direct end-user feature; this is what makes OCR (Milestone 8) and RAG ingestion (Milestone 9) actually asynchronous per their own design docs (`OCR_DESIGN.md`, `RAG_DESIGN.md`) instead of blocking a request thread, and is the prerequisite for the retention-purge and embedding-refresh scheduled jobs `DATABASE.md` §21 and `RAG_DESIGN.md` §3 assume exist.

**Scope**: A generic `JobPort`/`JobDispatcherPort` (enqueue), a worker-pool runner process (separate from the API process — a new deployable per `DEVOPS.md`), consumer-group-based Redis Streams handling with retry/backoff, DLQ promotion after N failures, and a `Scheduler` process wrapping the same enqueue mechanism on a cron cadence. Proven end-to-end with one trivial example job (not a business feature) before any real consumer exists.

**Files to Create**:
- `app/core/jobs/domain/{ports.py,entities.py}` — `JobDispatcherPort`, `JobHandlerPort`, `Job` entity — foundation-level (not a business module), since every future module will depend on it, matching how `app/domain/ports/rate_limiter_port.py` is foundation-level
- `app/core/jobs/infrastructure/{redis_streams_dispatcher.py,worker_runner.py,dead_letter.py}`
- `app/worker.py` — new process entry point (separate from `app/main.py`), per `DEVOPS.md` §4's distinct worker-pool deployment
- `app/scheduler.py` — new process entry point for `ARCHITECTURE.md` §13a's Scheduler (Kubernetes CronJobs invoking this)
- `charts/study-matrix/templates/workers/*.yaml`, `charts/study-matrix/templates/scheduler/cronjobs.yaml` — actually implementing what `DEVOPS.md` §2 only sketched
- `Dockerfile.worker` (or a multi-stage target in the existing `Dockerfile`)

**Files to Modify**:
- `app/core/container.py` — wire `JobDispatcherPort`
- `.github/workflows/ci.yml` — new job building/testing the worker image
- `docker-compose.yml` — add a `worker` service for local dev

**Database Changes**: None directly (jobs live in Redis Streams, not Postgres) — no migration.

**API Changes**: None (internal infrastructure; `/admin/dlq` from `API_SPEC.md` §11 is stubbed here with real DLQ inspection/replay, closing a gap the original API_SPEC left as a documented-but-unbuilt endpoint).

**Redis Changes**: `stream:{job-type}` and `stream:{job-type}.dlq` per `DATABASE.md` §10 — first real implementation of a key space that's been documented since Milestone 0 but never built.

**Qdrant Changes**: None.

**External Services**: None.

**Acceptance Criteria**: A job enqueued via the dispatcher is picked up by a worker process, executed, and acknowledged; a handler that raises 5 consecutive times is moved to the DLQ and triggers an alert (per `DEVOPS.md` §5's documented alert rule, wired for real here); `/admin/dlq` lists and replays a dead-lettered job; a scheduled job fires on its cron cadence in a local dev run.

**Unit Test Strategy**: Dispatcher/handler logic against a fake Redis client (or `fakeredis` if added as a dev dependency) — retry/backoff counting, DLQ-promotion threshold logic.

**Integration Test Strategy**: Real Redis via testcontainers — enqueue → worker consumes → ack; forced-failure job → DLQ after N attempts → replay succeeds. A second worker instance started concurrently must not double-process the same job (consumer-group semantics verified, not assumed).

**Performance Considerations**: Worker pool scaling is KEDA-driven off queue depth per `DEVOPS.md` §4 — this milestone must expose queue depth as a scrapable metric (Prometheus) for that to be wireable later; establishes the per-stage latency histogram pattern `DEVOPS.md` §5 documents.

**Security Considerations**: Worker processes run with the `system_worker` role's credentials (seeded in Milestone 2) — no worker ever holds a human-admin-equivalent token; job payloads containing any PII must not be logged in full (structured logging convention from Milestone 1 applies here too).

**Estimated Complexity**: Medium-Large (new deployable process type, concurrency-sensitive).

**Estimated Time**: 4-5 days.

---

## Milestone 6 — Object Storage & Signed Upload Infrastructure

**Objective**: Implement the S3-compatible object storage port/adapter, bucket layout, and signed-URL issuance `ARCHITECTURE.md` §21/§22 specify.

**Business Value**: No direct end-user feature; unblocks OCR (raw image uploads), RAG ingestion (source document files), and Diagram Generation (rendered output) — all three currently have no way to persist a binary artifact.

**Scope**: `ObjectStoragePort` (upload, signed-GET-URL, delete, lifecycle-tag), one adapter (MinIO for local/self-hosted parity with any S3-compatible provider, matching `ARCHITECTURE.md`'s cloud-agnostic-core rule), and the bucket-key-naming convention `ARCHITECTURE.md` §21 already specifies. A minimal `POST /uploads` smoke-test endpoint proves the path end-to-end without needing OCR to exist yet.

**Files to Create**:
- `app/domain/ports/object_storage_port.py` — foundation-level port (multiple future modules depend on it)
- `app/infrastructure/storage/{s3_compatible_adapter.py,key_naming.py}`
- `app/api/v1/uploads.py` (or a thin dedicated smoke-test router) — minimal, since real upload endpoints belong to OCR/RAG in later milestones; this one exists purely to prove the adapter works in production before a business module depends on it

**Files to Modify**:
- `app/core/config.py` — object storage endpoint/credentials settings
- `app/core/container.py` — wire the adapter
- `docker-compose.yml` — add a `minio` service for local dev
- `.env.example`

**Database Changes**: None.

**API Changes**: One minimal internal/debug endpoint only (not part of the public product surface); real upload flows attach to OCR (`POST /ocr/jobs`, already speced in Milestone 0) and RAG (`POST /knowledge/documents`) in Milestones 8-9.

**Redis Changes**: None.

**Qdrant Changes**: None.

**External Services**: **New** — an S3-compatible object store (MinIO self-hosted for dev/CI, matching `ARCHITECTURE.md`'s "no proprietary managed-service API in the domain layer" rule; AWS S3/GCS/Azure Blob are equally valid adapters behind the same port in production).

**Acceptance Criteria**: A file can be uploaded, retrieved via a short-lived signed URL, and the URL expires and stops working after its TTL; the bucket layout matches `ARCHITECTURE.md` §21's documented key convention exactly (verified by a test asserting the generated key shape, not just that *some* key was produced).

**Unit Test Strategy**: Key-naming logic (pure function, deterministic given tenant/user/object-id inputs) unit-tested without any real storage.

**Integration Test Strategy**: Real MinIO via testcontainers — upload → signed-URL fetch succeeds → after forced TTL expiry, fetch fails with the correct error.

**Performance Considerations**: Signed-URL generation must be a local cryptographic operation (no round-trip to the storage provider to mint one) — verify this is true of the chosen adapter, not assumed.

**Security Considerations**: No bucket or prefix is ever publicly listable (`SECURITY.md` §6) — add a test that an unsigned direct request to the bucket root is rejected. Raw uploads are never proxied through the CDN (`ARCHITECTURE.md` §22) — this milestone's storage tier has no CDN in front of it at all; that's Milestone 12's concern for diagrams specifically.

**Estimated Complexity**: Small-Medium.

**Estimated Time**: 2-3 days.

---

## Milestone 7 — Multi-LLM Gateway (Generation + Embeddings)

**Objective**: Implement the provider-agnostic LLM Gateway `ARCHITECTURE.md` §20 and `RAG_DESIGN.md` §3 specify — `LLMProviderPort`/`EmbeddingProviderPort`, at least two real provider adapters (BG-4's anti-lock-in requirement), routing/failover, and the `llm_requests` cost/token-accounting table `DATABASE.md` §2 already defines but nothing populates yet.

**Business Value**: This is the milestone that first makes a real call to an external AI provider — it is the enabling capability for every subsequent AI feature (OCR's math-recognition fallback aside, everything from RAG's query expansion to answer generation to diagram-spec creation routes through this gateway). Also directly delivers BG-4 (no vendor lock-in) and lays the groundwork for BG-6 (cost visibility).

**Scope**: Two provider adapters minimum (e.g., OpenAI + Anthropic, or OpenAI + a self-hosted-compatible endpoint) implementing both generation and embeddings where the provider supports both; health-based routing with circuit breaking (`CODING_STANDARDS.md` §5's retry/circuit-breaker convention, first real exercise of it); resolves *which* model to call via Milestone 3's Model Registry, never a hardcoded provider SDK call at any call site.

**Files to Create**:
- `app/modules/llm_gateway/domain/{entities,exceptions}.py`, `domain/ports/{llm_provider_port,embedding_provider_port}.py`
- `app/modules/llm_gateway/application/use_cases/{generate,embed}.py`
- `app/modules/llm_gateway/infrastructure/{openai_adapter,anthropic_adapter,models,repositories,circuit_breaker}.py`
- `app/modules/llm_gateway/api/{router,schemas}.py` — thin, mostly for `/admin/providers` config and `/analytics/cost` data feed, not a direct product-facing endpoint (this module is consumed internally by other modules, per `ARCHITECTURE.md` §3)
- `alembic/versions/0004_llm_gateway.py`

**Files to Modify**:
- `app/core/container.py` — wire provider adapters + routing policy
- `app/core/config.py` — provider API keys/endpoints (vault-sourced in production, `SECURITY.md` §3)
- `app/modules/identity/api/router.py` pattern reused for `/admin/providers` (per `API_SPEC.md` §11)

**Database Changes**: `llm_requests` (id, answer_id FK **nullable** — populated later once Milestone 13's `answers` table exists; this milestone's own internal calls, e.g. future re-ranking, also log here — see `DATABASE.md` §0's original design), provider, model, model_version, prompt_tokens, completion_tokens, total_tokens, cost_usd, latency_ms, routing_reason, status, created_at) — the table `DATABASE.md` §2/§0's changelog documented as a Milestone-0 addition, built for real here.

**API Changes**: `GET/PUT /admin/providers` (routing policy config), `GET /analytics/cost` data source established (dashboard itself is Milestone 16).

**Redis Changes**: `provider:health:{provider}` (10s TTL, `DATABASE.md` §10) — first real implementation.

**Qdrant Changes**: None directly (embeddings are generated here but stored by their respective consumers — RAG in Milestone 9, Memory in Milestone 11).

**External Services**: **New** — at least two LLM provider APIs (e.g., OpenAI, Anthropic), each requiring a vault-sourced API key.

**Acceptance Criteria**: A generation request routes to the healthy, cost-appropriate provider per the routing policy; killing one provider (simulated via a forced-failure test double or a deliberately-invalid key in a test environment) causes automatic failover to the other with no client-visible error; every call records a `llm_requests` row with accurate token counts and computed cost.

**Unit Test Strategy**: Routing-policy decision logic (given N providers with given health/cost, which is chosen) tested in isolation with fake provider health data; circuit-breaker state-machine tests (closed → open → half-open) without any real network call.

**Integration Test Strategy**: Real provider calls behind a feature flag / recorded-cassette approach (e.g., VCR-style request recording) for CI determinism and cost control — a small number of live-provider smoke tests run only in a gated, manually-triggered CI job (not every PR), consistent with not wanting every commit to incur real API cost; failover tested by pointing one adapter at an invalid endpoint and asserting the other still serves the request.

**Performance Considerations**: This is the first module whose latency directly counts against `ARCHITECTURE.md` §19's Performance Budget — the 5-second generation allocation there was written *for this module*; instrument accordingly from day one, not retrofitted.

**Security Considerations**: Provider API keys are vault-sourced (`SECURITY.md` §3), never logged; per `SECURITY.md` §5's prompt-injection defenses, this module is where the delimited-context prompt assembly and injection-pattern screening actually execute — it is the enforcement point the design docs describe, not merely a pass-through to the provider SDK.

**Estimated Complexity**: Large (external dependency reliability, circuit breaking, cost-sensitive testing).

**Estimated Time**: 5-7 days.

---

## Milestone 8 — OCR Subsystem

**Objective**: Implement the standalone OCR pipeline `OCR_DESIGN.md` specifies — preprocessing, multi-engine routing (PaddleOCR primary / EasyOCR secondary / Tesseract offline floor), confidence scoring, and the async job API `API_SPEC.md` §3 already contracts.

**Business Value**: The first genuinely new end-user-facing capability since Identity — "photograph a handwritten problem" (SRS.md's first user story) becomes possible standalone, independent of RAG/LLM/Orchestration existing yet.

**Scope**: `POST/GET/DELETE /ocr/jobs` exactly as speced; async via Milestone 5's job queue; uploads via Milestone 6's object storage; engine selection via Milestone 3's Model Registry. Ships as a genuinely standalone, demoable feature ("upload an image, get back structured text") without needing anything from Milestones 9-13.

**Files to Create**:
- `app/modules/ocr/domain/{entities,enums,exceptions}.py`, `domain/ports/{ocr_engine_port}.py`
- `app/modules/ocr/application/use_cases/{submit_ocr_job,get_ocr_job,process_ocr_job}.py` — the latter is the job *handler* invoked by a Milestone 5 worker, not an HTTP-triggered use case
- `app/modules/ocr/infrastructure/{paddleocr_adapter,easyocr_adapter,tesseract_adapter,preprocessing,models,repositories}.py`
- `app/modules/ocr/api/{router,schemas}.py`
- `alembic/versions/0005_ocr.py`

**Files to Modify**:
- `app/worker.py` (Milestone 5) — register the OCR job handler
- `app/core/container.py` — wire engine adapters
- `app/api/v1/router.py` — include OCR router
- Dockerfile / `docker-compose.yml` — GPU-capable base image variant if self-hosted PaddleOCR requires it (documented in `ARCHITECTURE.md` §17 as a separate node pool concern; for local dev, CPU inference is acceptable)

**Database Changes**: `ocr_jobs` (id, question_id FK **nullable** until Milestone 13, status, engine_used, confidence, storage_ref, regions jsonb, created_at, completed_at) — per `DATABASE.md` §2's original schema, corrected in Milestone 0's changelog to store the full `regions[]` array, built for real here.

**API Changes**: `POST /ocr/jobs`, `GET /ocr/jobs/{id}`, `DELETE /ocr/jobs/{id}` (`API_SPEC.md` §3, unchanged from spec).

**Redis Changes**: None new (reuses Milestone 5's job-queue key spaces).

**Qdrant Changes**: None.

**External Services**: Self-hosted OCR engines (PaddleOCR/EasyOCR as Python libraries or a sidecar inference service; Tesseract as a system binary) — no new *external network* dependency, but real, potentially GPU-bound compute.

**Acceptance Criteria**: A submitted image is preprocessed (deskew/denoise), routed per-region to the correct engine, and returns structured output matching `OCR_DESIGN.md` §8's schema with per-region confidence; a low-confidence region triggers the documented fallback chain (primary → secondary → Tesseract) and is flagged in `warnings` if still low after all three.

**Unit Test Strategy**: Preprocessing functions (deskew angle detection, etc.) and the engine-routing decision logic tested with synthetic/fixture images, no real OCR model invocation required for routing-logic correctness.

**Integration Test Strategy**: Real engine adapters against real (small, committed) fixture images with known expected text — printed, handwritten, and equation samples — asserting accuracy meets `SRS.md` §9's targets on the fixture set (not the full production accuracy bar, which needs Milestone 15's Evaluation Framework and a real golden dataset).

**Performance Considerations**: `ARCHITECTURE.md` §19 budgets ≤4s for OCR within the 15s image-doubt p95 — this milestone must be benchmarked against that in isolation (job submission to completion), before Question Orchestration (Milestone 13) adds it to the composite budget.

**Security Considerations**: Malware scanning and MIME/magic-byte validation (`SECURITY.md` §6) happen before any file reaches an OCR engine — this is the first milestone handling arbitrary user-uploaded binaries and must implement that gate, not defer it. OCR output is untrusted text per `SECURITY.md` §5b — this milestone's output schema is consumed by Milestone 13's prompt assembly, which is where injection screening applies; this milestone's own responsibility is only to not itself trust OCR text as a control-flow input anywhere internally.

**Estimated Complexity**: Large (multiple ML engines, image processing, GPU considerations).

**Estimated Time**: 6-8 days.

---

## Milestone 9 — Knowledge & RAG: Ingestion Pipeline

**Objective**: Implement document ingestion (`RAG_DESIGN.md` §2) — parsing, chunking, embedding (via Milestone 7), and Qdrant storage, plus the content-admin API (`API_SPEC.md` §5).

**Business Value**: Enables content admins to build the knowledge base (SRS.md user story: "upload new textbook PDFs") — a prerequisite for any answer ever having a real citation, but independently valuable and testable as "can I ingest and later find a document" without answer generation existing yet.

**Scope**: `POST/GET/DELETE /knowledge/documents`, PDF/DOCX parsing with OCR fallback for scanned pages (calling Milestone 8's OCR as a library dependency, not a duplicated engine), semantic chunking, embedding via Milestone 7, versioned Qdrant collection writes (`kb_chunks_v{n}` per `DATABASE.md` §11). Ingestion itself runs as a Milestone 5 background job (documents can be large).

**Files to Create**:
- `app/modules/knowledge/domain/{entities,enums,exceptions}.py`, `domain/ports/{document_parser_port,chunker_port}.py`
- `app/modules/knowledge/application/use_cases/{ingest_document,retire_document,process_ingestion_job}.py`
- `app/modules/knowledge/infrastructure/{pdf_parser,docx_parser,semantic_chunker,qdrant_kb_adapter,models,repositories}.py`
- `app/modules/knowledge/api/{router,schemas}.py`
- `alembic/versions/0006_knowledge_ingestion.py`

**Files to Modify**:
- `app/worker.py` — register the ingestion job handler
- `app/core/container.py` — wire parser/chunker adapters

**Database Changes**: `documents` (id, tenant_id FK nullable, title, subject, grade_level, version, status, ingested_at), `chunks` (id, document_id FK, sequence_no, content, embedding_ref, embedding_model_version, metadata jsonb) — per `DATABASE.md` §2, including Milestone 0's tenant-scoping and embedding-versioning corrections, built for real here.

**API Changes**: `POST/GET/DELETE /knowledge/documents`, `GET /knowledge/documents/{id}` (`API_SPEC.md` §5).

**Redis Changes**: `cache:chunk:{chunk_id}` hot-chunk cache (`DATABASE.md` §10) — written here, first consumed in Milestone 10.

**Qdrant Changes**: **First real Qdrant writes** — `kb_chunks_v{n}` collection created and populated per `DATABASE.md` §11's schema (payload: `document_id`, `subject`, `grade_level`, `tenant_id`, `chunk_id`, `document_version`, `embedding_model_version`).

**External Services**: None new (embedding calls go through Milestone 7's gateway).

**Acceptance Criteria**: A PDF (including scanned pages routed through OCR) is parsed, chunked without splitting mid-equation/mid-table, embedded, and stored with correct metadata; retiring a document excludes it from future retrieval while historical citations (once Milestone 13 exists) remain resolvable; re-ingesting the same title creates a new version rather than overwriting.

**Unit Test Strategy**: Chunking boundary logic (never splits mid-table/mid-equation) tested against fixture documents with known structure; parser adapters tested against fixture files with expected extracted text.

**Integration Test Strategy**: Real Postgres + Qdrant via testcontainers — full ingestion job run end-to-end, asserting both the relational row and the Qdrant point exist with matching `embedding_ref`; version-retirement behavior verified against real queries.

**Performance Considerations**: `SRS.md` §9's 500 pages/minute-per-worker throughput target is this milestone's to hit — benchmark chunking+embedding throughput in isolation before assuming Milestone 5's worker pool sizing is adequate.

**Security Considerations**: Ingestion is `content_admin`-only, tenant-scoped (a `content_admin` cannot ingest into another tenant's knowledge base — reuses Milestone 4's tenant-isolation pattern); per `SECURITY.md` §5a's poisoned-document threat model, ingested content is screened for injection patterns *at ingestion time* in addition to at retrieval time (Milestone 10's responsibility) — belt-and-suspenders per the design doc's explicit rationale.

**Estimated Complexity**: Large (multiple parsers, chunking correctness, first Qdrant integration).

**Estimated Time**: 6-8 days.

---

## Milestone 10 — Knowledge & RAG: Hybrid Retrieval & Re-ranking

**Objective**: Implement query-time retrieval (`RAG_DESIGN.md` §4/§5) — hybrid dense+BM25 search, cross-encoder re-ranking (with the fallback behavior Milestone 0's readiness review required), context compression, and the LangGraph-orchestrated retrieval graph.

**Business Value**: Completes the "can I find relevant content for a question" loop — independently testable via the debug `GET /knowledge/search` endpoint without answer generation (Milestone 13) existing yet.

**Scope**: Reciprocal-rank-fusion of dense (Qdrant) + sparse (BM25, likely via a Postgres full-text index or a dedicated search library) results, cross-encoder re-ranking with Redis-cached results and the documented graceful-degradation fallback when the re-ranker is unavailable, LangGraph state machine for the retrieve→grade→rewrite loop (`RAG_DESIGN.md` §5).

**Files to Create**:
- `app/modules/knowledge/domain/ports/{reranker_port}.py`
- `app/modules/knowledge/application/use_cases/{search_knowledge_base}.py`
- `app/modules/knowledge/application/graphs/retrieval_graph.py` — the LangGraph definition
- `app/modules/knowledge/infrastructure/{hybrid_search,cross_encoder_reranker,bm25_index}.py`

**Files to Modify**:
- `app/modules/knowledge/api/router.py` — add `GET /knowledge/search`
- `app/modules/knowledge/infrastructure/models.py` — full-text search index on `chunks.content` if BM25 is Postgres-native

**Database Changes**: GIN full-text index on `chunks.content` (if BM25 is Postgres-native rather than an external search engine) — additive migration, no new tables.

**API Changes**: `GET /knowledge/search` (`API_SPEC.md` §5, admin/content-admin debug tool — the real consumer is internal, via Milestone 13).

**Redis Changes**: `cache:rerank:{query_hash}` (`DATABASE.md` §10/`ARCHITECTURE.md` §17) — first real implementation.

**Qdrant Changes**: Read-path only — pre-filtered `kb_chunks_v{n}` queries by `tenant_id`/`subject`/`grade_level` (`DATABASE.md` §18's pre-filtering-not-post-filtering requirement, tested explicitly).

**External Services**: A cross-encoder re-ranking model — either self-hosted (a small transformer model, CPU/GPU-inference) or via Milestone 7's LLM Gateway if the chosen approach is LLM-based re-ranking; recommend self-hosted for latency (`ARCHITECTURE.md` §19's 2s retrieval budget is tight for an LLM round-trip re-rank).

**Acceptance Criteria**: A query returns results ranked by fused dense+sparse score, re-ranked, with metadata-filtered scope correctly excluding other tenants'/subjects' content; killing the re-ranker (simulated) falls back to fused-score ordering rather than failing the request, matching the documented fallback exactly.

**Unit Test Strategy**: Reciprocal-rank-fusion math (given two ranked lists, assert the fused order) and the LangGraph node transition logic (grade → rewrite loop bound at 2 retries) tested without any real search backend.

**Integration Test Strategy**: Real Qdrant + Postgres — ingest fixture content (reusing Milestone 9's ingestion), run real hybrid queries, assert recall against a small known-relevant fixture set (a scaled-down preview of Milestone 15's full evaluation harness).

**Performance Considerations**: This is the other half of `ARCHITECTURE.md` §19's 2s retrieval budget — benchmark hybrid search + re-rank latency at realistic corpus size (thousands of chunks minimum, not just the handful of fixture documents used for correctness tests).

**Security Considerations**: Every query is tenant-filtered at the Qdrant payload level structurally (`DATABASE.md` §11-12) — add an explicit cross-tenant-leakage test (query as tenant A, assert tenant B's exclusive content never appears), not just trust the filter clause is present in code.

**Estimated Complexity**: Large (hybrid search correctness, LangGraph orchestration, re-ranker latency).

**Estimated Time**: 6-8 days.

---

## Milestone 11 — Memory Engine

**Objective**: Implement session/long-term/semantic memory per `MEMORY_ENGINE.md` — Redis short-term window, async long-term extraction (via Milestone 5's workers + Milestone 7's LLM), Qdrant semantic memory, and retrieval-time fusion.

**Business Value**: Enables the "assistant remembers what we discussed" user story — independently testable by directly exercising the memory read/write use cases (append a turn, verify it's retrievable and correctly summarized/fused) without Question Orchestration existing yet.

**Scope**: Session-window read/write (`session:{user_id}:{conversation_id}`, already-corrected key format from Milestone 0), inline conversation summarization, async fact-extraction worker, `memory_semantic` Qdrant collection, retrieval-time fusion logic, and the `/memory` API (`API_SPEC.md` §8).

**Files to Create**:
- `app/modules/memory/domain/{entities,enums,exceptions}.py`, `domain/ports/{memory_repository_port}.py`
- `app/modules/memory/application/use_cases/{append_turn,summarize_session,extract_long_term_facts,retrieve_memory_context,delete_memory_item,erase_all_memory}.py`
- `app/modules/memory/infrastructure/{redis_session_store,postgres_summary_store,qdrant_semantic_memory,extraction_prompt_adapter,models,repositories}.py`
- `app/modules/memory/api/{router,schemas}.py`
- `alembic/versions/0007_memory.py`

**Files to Modify**:
- `app/worker.py` — register the extraction and cleanup-sweep job handlers
- `app/scheduler.py` (Milestone 5) — register the memory-expiry sweep cron job (`MEMORY_ENGINE.md` §11)

**Database Changes**: `memory_items` (id, user_id FK, memory_type, content, embedding_ref, embedding_model_version, importance_score, expires_at, created_at) — per `DATABASE.md` §2, plus a `conversation_summaries` table (`conversations.id` FK, summary_text, updated_at) that `DATABASE.md` didn't separately enumerate (the rolling summary was described as living "against the `conversations` row," which needs its own table or column — a small additive gap resolved here, documented rather than silently patched, consistent with how Milestone 2 handled its own two gaps).

**API Changes**: `GET /memory`, `DELETE /memory/{id}`, `DELETE /memory` (`API_SPEC.md` §8, full erasure — GDPR/COPPA path).

**Redis Changes**: `session:{user_id}:{conversation_id}` (`DATABASE.md` §10, corrected key format) — first real implementation.

**Qdrant Changes**: **New collection** `memory_semantic` (`DATABASE.md` §11), strictly filtered by `user_id` on every query — structural isolation, not policy-only (mirrors Milestone 10's tenant-isolation testing rigor, applied to per-user isolation here).

**External Services**: None new (extraction/summarization calls go through Milestone 7's gateway).

**Acceptance Criteria**: A conversation turn is written to the session window and retrievable; when the window exceeds its limit, older turns are correctly summarized rather than dropped; an extracted long-term fact is retrievable by semantic search filtered to the owning user only; a full memory erasure request removes data from Postgres, Redis, and Qdrant all three (not just the relational row).

**Unit Test Strategy**: Extraction prompt's extract-or-abstain classification logic and importance-score-based eviction-when-over-budget logic tested against fakes, mirroring Identity's fake-UoW pattern.

**Integration Test Strategy**: Real Redis + Postgres + Qdrant — full lifecycle: append turns past the window limit → verify summarization → trigger extraction worker → verify semantic-memory write → verify retrieval fusion respects the token budget split (`MEMORY_ENGINE.md` §7's 60/20/20-style allocation) → verify full erasure clears all three stores.

**Performance Considerations**: Session read/write must stay O(1) (`MEMORY_ENGINE.md` §12) — benchmark to confirm no accidental Postgres round-trip was introduced on the hot turn-append path.

**Security Considerations**: Structural per-user isolation on `memory_semantic` (same rigor as Milestone 10's tenant test); extraction explicitly excludes special-category data (`MEMORY_ENGINE.md` §10) — add a test asserting a turn containing health/financial content does not produce an extracted `memory_items` row for those categories, not just that the prompt instructs the model not to.

**Estimated Complexity**: Large (three storage tiers, async extraction correctness, privacy-critical erasure path).

**Estimated Time**: 6-7 days.

---

## Milestone 12 — Diagram Generation Service

**Objective**: Implement the diagram-worthiness classifier, spec generation, and Mermaid/SVG rendering pipeline `ARCHITECTURE.md` §12 specifies.

**Business Value**: Delivers the "diagram generated when a concept is easier to see visually" user story — kept independently testable by exposing a generic `POST /diagrams` (render-from-spec) capability rather than requiring `POST /answers/{answer_id}/diagrams` to work first, decoupling it from Question Orchestration.

**Scope**: An LLM-based (Milestone 7) diagram-worthiness classifier and spec builder, a Mermaid/SVG renderer, storage via Milestone 6, and CDN delivery per `ARCHITECTURE.md` §22 (content-addressed keys, no cache invalidation ever needed).

**Files to Create**:
- `app/modules/diagram/domain/{entities,enums,exceptions}.py`, `domain/ports/{diagram_renderer_port}.py`
- `app/modules/diagram/application/use_cases/{detect_diagram_worthiness,generate_diagram}.py`
- `app/modules/diagram/infrastructure/{mermaid_renderer,svg_renderer,cdn_adapter,models,repositories}.py`
- `app/modules/diagram/api/{router,schemas}.py`
- `alembic/versions/0008_diagrams.py`

**Files to Modify**:
- `app/core/container.py` — wire renderer + CDN adapters

**Database Changes**: `diagrams` (id, answer_id FK **nullable** until Milestone 13, diagram_type, storage_ref, created_at) per `DATABASE.md` §2.

**API Changes**: `POST /diagrams` (new, generic — spec in, rendered+stored+CDN-fronted reference out), `GET /diagrams/{id}` (`API_SPEC.md` §6); `POST /answers/{answer_id}/diagrams` added in Milestone 13 once `answers` exists, as a thin wrapper over this milestone's core capability.

**Redis Changes**: None.

**Qdrant Changes**: None.

**External Services**: None new (worthiness/spec generation via Milestone 7's gateway); introduces a CDN in front of Milestone 6's object storage (a new piece of infrastructure — could be a managed CDN or a self-hosted reverse-proxy cache, per `ARCHITECTURE.md` §22's cloud-agnostic framing).

**Acceptance Criteria**: Given structured answer content, the classifier correctly triggers (or skips) diagram generation; a generated diagram renders correctly, is stored with a content-addressed key, and is served through the CDN with a long cache TTL; a content change produces a different key (never requires invalidation, per the design).

**Unit Test Strategy**: Renderer correctness (given a spec, assert valid Mermaid/SVG output) tested without any LLM call; content-addressing key derivation tested as a pure function.

**Integration Test Strategy**: Real object storage (Milestone 6) — generate → store → fetch via signed/CDN URL → assert byte-identical content; classifier tested against fixture answer content with known expected trigger/skip outcomes.

**Performance Considerations**: Diagram generation is explicitly *excluded* from the core answer p95 budget (`ARCHITECTURE.md` §19 — "async, best-effort") — this milestone must not become a blocking dependency of the answer-generation critical path when Milestone 13 wires it in; verify the async/non-blocking contract here, before Orchestration exists to accidentally violate it.

**Security Considerations**: Rendered diagrams must not leak the underlying raw student upload (they're derived, sanitized structured content by the time they reach this module) — verify no path exists for a raw image to pass through this service unrendered.

**Estimated Complexity**: Medium.

**Estimated Time**: 4-5 days.

---

## Milestone 13 — Question Orchestration, Answer Generation & Citation

**Objective**: The integration milestone — implement `questions`/`answers`/`citations`, the async SSE-streamed answer-generation flow `ARCHITECTURE.md` §7/§7a specifies exactly, composing Milestones 7 through 12 into the product's core value loop.

**Business Value**: This is the milestone that makes Study Matrix actually answer a doubt end-to-end with a citation — the core product loop every business goal (BG-1 through BG-6) is ultimately measured against.

**Scope**: `POST /questions` (202 + `stream_url`), `GET /questions/{id}/stream` (SSE per `API_SPEC.md` §4a exactly — token/citation/diagram/done/error events, `Last-Event-ID` reconnection), `GET /questions/{id}` (polling fallback), `POST /questions/{id}/regenerate`, the Citation module (resolves chunks/prior-answers to citation records), and the composition logic tying OCR → RAG retrieval → Memory fetch → LLM Gateway generate (streamed) → grounding/safety guardrails → Citation → optional Diagram → persist → SSE emit, exactly as `ARCHITECTURE.md` §7's sequence diagram specifies.

**Files to Create**:
- `app/modules/orchestration/domain/{entities,enums,exceptions}.py`
- `app/modules/orchestration/application/use_cases/{submit_question,regenerate_answer,get_question}.py`
- `app/modules/orchestration/application/graphs/answer_generation_graph.py` — the full LangGraph pipeline
- `app/modules/orchestration/infrastructure/{sse_event_publisher,models,repositories}.py`
- `app/modules/orchestration/api/{router,schemas,sse.py}`
- `app/modules/citation/domain/{entities,ports}.py`, `application/use_cases/resolve_citations.py`, `infrastructure/{models,repositories}.py`
- `alembic/versions/0009_questions_answers_citations.py`

**Files to Modify**:
- `app/worker.py` — register the answer-generation job handler (the SSE-streaming response is served from the API process, but the underlying generation work may run in a worker depending on final SSE-vs-worker architecture chosen at implementation time — flagged as an implementation decision, not pre-decided here)
- `app/modules/ocr/infrastructure/models.py` — `ocr_jobs.question_id` FK now populated
- `app/modules/diagram/infrastructure/models.py` — `diagrams.answer_id` FK now populated
- `app/modules/llm_gateway/infrastructure/models.py` — `llm_requests.answer_id` FK now populated
- `docs/API_SPEC.md` §4/§4a — mark implemented

**Database Changes**: `questions` (id, conversation_id FK, raw_text, source_type, ocr_job_id FK, status, created_at), `answers` (id, question_id FK, content, status, created_at, completed_at), `citations` (id, answer_id FK, chunk_id FK nullable, cited_answer_id FK nullable self-referential, no_source_disclosed boolean, source_title, source_locator, relevance_score) — the exact schema Milestone 0's corrections specified, built for real here; also `conversations` (id, user_id FK, tenant_id FK, title, status, created_at, last_active_at) if not already covered by Milestone 11's `conversation_summaries` addition.

**API Changes**: `POST /questions`, `GET /questions/{id}/stream`, `GET /questions/{id}`, `POST /questions/{id}/regenerate` (`API_SPEC.md` §4/§4a); `GET /answers/{answer_id}/citations`, `GET /citations/{id}` (`API_SPEC.md` §7); `POST /answers/{answer_id}/diagrams` (thin wrapper over Milestone 12).

**Redis Changes**: SSE event log for `Last-Event-ID` reconnection (`ARCHITECTURE.md` §7a) — short-lived, per-answer TTL.

**Qdrant Changes**: None new (reads Milestones 10's and 11's collections).

**External Services**: None new (composes Milestones 7-12).

**Acceptance Criteria**: Submitting a text or image doubt returns `202` immediately; connecting to the SSE stream receives token events as generation proceeds, then a citation event, optionally a diagram event, then done; every claim traced to retrieved context has a resolvable citation, and claims with none are explicitly disclosed as ungrounded (`BG-2`/`FR-5`, testable end-to-end for the first time); disconnecting and reconnecting with `Last-Event-ID` resumes without re-processing; polling `GET /questions/{id}` returns the identical terminal state as the SSE stream's final event.

**Unit Test Strategy**: The LangGraph pipeline's node-transition logic (grounding-check pass/fail → regen loop, bounded per `RAG_DESIGN.md` §5/§8) tested with fakes for every port it composes (OCR, retrieval, memory, LLM, citation, diagram) — this is the module most exercised by Milestone 2's established fake-UoW-and-fake-ports pattern, now composing six fakes instead of seven repositories.

**Integration Test Strategy**: The full real-infrastructure stack (Postgres, Redis, Qdrant, real or recorded-cassette LLM calls) — end-to-end: submit a doubt with known fixture knowledge-base content ingested (Milestone 9/10) → stream the SSE response → assert token events arrive, citations resolve to the real ingested chunk, and the final persisted `answers` row matches the streamed content exactly (no drift between what was streamed and what was saved). Also: SSE reconnection test (drop the connection mid-stream, reconnect with `Last-Event-ID`, assert no duplicate/missing tokens).

**Performance Considerations**: This is where `ARCHITECTURE.md` §19's full composite Performance Budget (8.5s text / 12.5s image) is finally measurable end-to-end — every prior milestone's isolated benchmark either holds up under composition or this milestone surfaces exactly where it doesn't; budget-breach alerting (`DEVOPS.md` §5) becomes meaningful for the first time here.

**Security Considerations**: This is the enforcement point for `SECURITY.md` §5's full prompt-injection defense (OCR text + user text + retrieved context all converge into one prompt here) and §5c's AI Safety Layer gate before any answer reaches a client — both must be verified end-to-end, not just unit-tested per upstream module in isolation.

**Estimated Complexity**: Extra Large (the whole system's integration point; SSE streaming correctness; six-module composition).

**Estimated Time**: 8-10 days.

---

## Milestone 14 — Feedback & Conversation History

**Objective**: Implement `/answers/{id}/feedback` and `/conversations` per `API_SPEC.md` §9/§10.

**Business Value**: Closes the user-facing loop (view past doubts, rate an answer) and — more importantly — is the first real signal source for Milestone 15's quality evaluation and Milestone 16's dashboards.

**Scope**: Feedback capture (idempotent per `answer_id`+`user_id`), conversation list/retrieve/delete (soft-delete per `DATABASE.md` §6, then scheduled hard-purge via Milestone 5's scheduler).

**Files to Create**:
- `app/modules/feedback/domain/{entities,exceptions}.py`, `application/use_cases/{submit_feedback,get_feedback}.py`, `infrastructure/{models,repositories}.py`, `api/{router,schemas}.py`
- `app/modules/orchestration/application/use_cases/{list_conversations,get_conversation,delete_conversation}.py` (conversation history is Orchestration-owned data, per `ARCHITECTURE.md` §3's "Feedback & History" module boundary — implemented as an Orchestration sub-concern here rather than a fully separate module, since `conversations` already lives there from Milestone 13)
- `alembic/versions/0010_feedback.py`

**Files to Modify**:
- `app/modules/orchestration/api/router.py` — add `/conversations` routes
- `app/scheduler.py` — register the conversation-purge sweep job (`DATABASE.md` §21)

**Database Changes**: `feedback` (id, answer_id FK, user_id FK, sentiment, comment, created_at) per `DATABASE.md` §2.

**API Changes**: `POST/GET /answers/{answer_id}/feedback`, `GET /conversations`, `GET /conversations/{id}`, `DELETE /conversations/{id}` (`API_SPEC.md` §9/§10).

**Redis Changes**: None.

**Qdrant Changes**: None.

**External Services**: None.

**Acceptance Criteria**: Submitting feedback twice for the same answer updates rather than duplicates; a deleted conversation is immediately hidden from listing but only hard-purged after the retention window (`DATABASE.md` §21); a `support_agent` can view (never modify) another user's conversation per the read-only role semantics established in Milestone 2.

**Unit Test Strategy**: Idempotent-upsert logic for feedback; soft-delete state-transition tests, mirroring Identity's session-revocation test pattern.

**Integration Test Strategy**: Real Postgres — full HTTP flow including the `support_agent` read-only cross-user access test (directly reusing Milestone 2's `test_revoking_someone_elses_session_returns_not_found`-style pattern, adapted for read-allow/write-deny instead of pure deny).

**Performance Considerations**: Conversation listing must be paginated (cursor-based, per `API_SPEC.md` §1) and served from a read replica if available — low risk at this milestone's data volume, but the query pattern should be replica-safe from the start.

**Security Considerations**: `support_agent`'s read-only access is enforced at the ABAC layer (`SECURITY.md` §2), not just omitted from the UI — add a direct API-level test attempting a write as `support_agent` and asserting `403`.

**Estimated Complexity**: Small-Medium.

**Estimated Time**: 3-4 days.

---

## Milestone 15 — Evaluation Framework, Hallucination & Safety Metrics

**Objective**: Complete `AI_PLATFORM.md` §3/§6 — golden-dataset-based evaluation runs, the CI promotion gate, and production-sampling hallucination/safety scoring.

**Business Value**: This is what makes `SRS.md` §9's hard accuracy targets (recall@10 ≥ 92%, OCR accuracy floors) *enforced*, not just aspirational — and is the prerequisite for ever safely promoting a new model/prompt version without regressing quality, now that Milestone 13 means a regression is user-visible.

**Scope**: Golden dataset storage/versioning (Milestone 6's object storage), evaluation-run execution on Milestone 5's `eval-workers` pool, the `shadow → canary` promotion gate wired into Milestone 3's Model Registry, production-sampling grounding/safety re-scoring of live answers.

**Files to Create**:
- `app/modules/ai_platform/domain/entities.py` additions (`EvaluationRun`, `AnswerQualitySignal`)
- `app/modules/ai_platform/application/use_cases/{run_evaluation,sample_production_answer_for_scoring,gate_promotion}.py`
- `app/modules/ai_platform/infrastructure/{golden_dataset_loader,safety_classifier_adapter,models,repositories}.py`
- `alembic/versions/0011_evaluation_framework.py`
- `.github/workflows/ci.yml` addition — the eval-gate job `DEVOPS.md` §1 already sketched but couldn't wire up before this milestone existed

**Files to Modify**:
- `app/scheduler.py` — register the weekly regression-eval cron job
- `app/modules/ai_platform/application/use_cases/promote_model.py` (Milestone 3) — now actually blocks on a passing evaluation run instead of being unconditional

**Database Changes**: `eval_runs` (id, subsystem, dataset_version, model_version_id FK, prompt_version_id FK nullable, metric_name, metric_value, passed, created_at), `answer_quality_signals` (id, answer_id FK, grounding_score, safety_flags jsonb, created_at) per `AI_PLATFORM.md` §3/§6.

**API Changes**: `/analytics/quality` data source established (dashboard is Milestone 16); `/admin/safety-queue` (human-review queue for flagged content, `AI_PLATFORM.md` §6).

**Redis Changes**: None new.

**Qdrant Changes**: None new.

**External Services**: A content-safety classifier — either a small self-hosted model or a call through Milestone 7's gateway to a moderation-specific endpoint.

**Acceptance Criteria**: A candidate model/prompt version cannot be promoted `canary → active` if its evaluation run fails an `SRS.md` §9 threshold (verified by a test that attempts exactly this and asserts rejection); a production answer sampled for safety scoring that trips a threshold is routed to the review queue, not silently shown or silently dropped.

**Unit Test Strategy**: Gate logic (given eval results, allow/deny promotion) tested against fakes without running a real evaluation; safety-threshold routing logic tested against fixture classifier outputs.

**Integration Test Strategy**: A real (small, committed) golden dataset run end-to-end through the eval-worker pool (Milestone 5) against a real Milestone 13 answer-generation call, asserting the resulting `eval_runs` row and pass/fail determination are correct.

**Performance Considerations**: Evaluation runs and production sampling both execute off the request-critical path entirely (async workers) — verify no synchronous coupling was accidentally introduced between answer delivery (Milestone 13) and safety scoring.

**Security Considerations**: This module is `AI_PLATFORM.md` §6's safety enforcement point for minors-adjacent content (`SECURITY.md` §5c/§12b) — the review queue must retain flagged content for audit rather than silently discard it, per the design's explicit requirement.

**Estimated Complexity**: Large (new async pipeline, ties into CI, correctness-critical gating logic).

**Estimated Time**: 6-7 days.

---

## Milestone 16 — Analytics & Monitoring Dashboards

**Objective**: Implement `/analytics/usage`, `/analytics/quality`, `/analytics/cost` per `API_SPEC.md` §12, and the materialized-view aggregation pipeline `DATABASE.md` §17 specifies.

**Business Value**: Directly delivers BG-6 (operational visibility) — the first milestone where platform admins can see usage, quality, and cost trends rather than only individual records.

**Scope**: Scheduled materialized-view refresh (Milestone 5), the three analytics endpoints reading from replicas (`DATABASE.md` §18), and wiring Milestone 7's cost data + Milestone 15's quality signals into a coherent dashboard data layer.

**Files to Create**:
- `app/modules/analytics/domain/entities.py`, `application/use_cases/{get_usage_report,get_quality_report,get_cost_report}.py`, `infrastructure/{materialized_view_repository,models}.py`, `api/{router,schemas}.py`
- SQL migration defining the materialized views themselves (`alembic/versions/0012_analytics_views.py`)

**Files to Modify**:
- `app/scheduler.py` — register the materialized-view refresh cron job

**Database Changes**: `analytics_events` (id, event_type, tenant_id, user_id, provider, latency_ms, cost_usd, tokens, created_at, partitioned monthly per `DATABASE.md` §4) plus the materialized views themselves (daily/weekly usage, cost-by-provider, quality-signal rollups).

**API Changes**: `GET /analytics/usage`, `GET /analytics/quality`, `GET /analytics/cost` (`API_SPEC.md` §12) — all `platform_admin`-only.

**Redis Changes**: None new.

**Qdrant Changes**: None.

**External Services**: None.

**Acceptance Criteria**: Usage/quality/cost reports reflect real Milestone 13/14/15 activity within one refresh cycle; queries are served from a read replica (verified by connection routing, not assumed) and complete well within an admin-dashboard-acceptable latency even at realistic data volume (partition pruning verified to actually engage, not just configured).

**Unit Test Strategy**: Report-shaping/aggregation logic tested against fixture rollup data, independent of the real materialized-view refresh mechanism.

**Integration Test Strategy**: Real Postgres — seed `analytics_events`, run the refresh job, query the three report endpoints, assert figures match hand-computed expectations from the seeded data.

**Performance Considerations**: This is the milestone that proves out (or disproves) `DATABASE.md` §4's partitioning strategy under real query patterns — benchmark a report query against a partition-pruned vs. unpruned scenario to confirm the partitioning is actually load-bearing.

**Security Considerations**: All three endpoints are tenant-scoped for `platform_admin`s who aren't `super_admin` (reuses Milestone 4's isolation pattern) — a tenant's platform_admin must never see another tenant's cost/usage data.

**Estimated Complexity**: Medium.

**Estimated Time**: 4-5 days.

---

## Milestone 17 — OAuth2 & MFA (Identity Completion)

**Objective**: Implement the two capabilities Milestone 2 explicitly deferred — OAuth2 (Google/Microsoft) per `API_SPEC.md` §2's original stub, and TOTP-based MFA per `SECURITY.md` §1.

**Business Value**: Lowers registration friction (social login) and closes a real security gap for privileged roles (`platform_admin`/`content_admin` currently have no MFA option at all, contrary to `SECURITY.md` §1's stated intent). **No dependency on any AI-pipeline milestone** — could ship any time after Milestone 2 if reprioritized.

**Scope**: Authorization Code + PKCE OAuth2 flow for two providers, TOTP enrollment/verification, and MFA-required enforcement for privileged roles.

**Files to Create**:
- `app/modules/identity/application/use_cases/{start_oauth_flow,complete_oauth_flow,enroll_mfa,verify_mfa}.py`
- `app/modules/identity/infrastructure/{google_oauth_adapter,microsoft_oauth_adapter,totp_adapter}.py`
- `alembic/versions/0013_oauth_and_mfa.py`

**Files to Modify**:
- `app/modules/identity/api/router.py` — `/auth/oauth/{provider}/start`/`callback` (already documented, unimplemented since Milestone 2), new `/auth/mfa/enroll`, `/auth/mfa/verify`
- `app/modules/identity/domain/entities.py` — `User.mfa_secret_hash` (nullable), `User.mfa_enabled`
- `app/modules/identity/application/use_cases/auth_use_cases.py` (`LoginUseCase`) — branch to an MFA-challenge step when enabled, without breaking the existing non-MFA path (regression risk flagged explicitly — this modifies Milestone 2's most-tested use case)

**Database Changes**: `users.mfa_secret_hash` (nullable), `users.mfa_enabled` (default false); `oauth_identities` (id, user_id FK, provider, provider_user_id, created_at) for account linking.

**API Changes**: `GET /auth/oauth/{provider}/start`, `GET /auth/oauth/{provider}/callback` (`API_SPEC.md` §2, now implemented), `POST /auth/mfa/enroll`, `POST /auth/mfa/verify`.

**Redis Changes**: Short-lived OAuth `state`/PKCE-verifier storage (CSRF protection for the flow itself).

**Qdrant Changes**: None.

**External Services**: **New** — Google and Microsoft OAuth2 identity provider endpoints.

**Acceptance Criteria**: A user can register/login via Google or Microsoft, with account linking if the email already exists; a `platform_admin` can enroll TOTP and subsequent logins require the second factor; the existing non-MFA login flow (157 tests from Milestone 2) continues to pass unmodified — this is the explicit regression gate for this milestone.

**Unit Test Strategy**: PKCE challenge/verifier generation and state-parameter CSRF-binding logic tested in isolation; TOTP code verification against known RFC 6238 test vectors (not a live authenticator app).

**Integration Test Strategy**: OAuth flows tested against provider sandbox/test environments (not production Google/Microsoft accounts) or a recorded-response approach for CI determinism, mirroring Milestone 7's cassette strategy for the same "real external identity provider, don't hit it on every CI run" reason; MFA-required login tested end-to-end against real Postgres+Redis, reusing Milestone 2's `app_client` integration fixture.

**Performance Considerations**: Negligible — auth flows are low-frequency relative to the answer-generation hot path.

**Security Considerations**: This is the highest-risk milestone in the entire roadmap purely because it modifies Milestone 2's already-hardened, already-audited login path — every change must be additive (a new branch, not a rewritten one) and the full Milestone 2 regression suite must pass before this milestone is considered complete, not just its own new tests. OAuth `state` parameter and PKCE verifier prevent CSRF/authorization-code-interception per standard OAuth2 security practice; TOTP secrets are encrypted at rest (`SECURITY.md` §8's field-level envelope encryption, first real use of that documented-but-unused capability).

**Estimated Complexity**: Medium-Large (external IdP integration + modifying a hardened, high-test-coverage existing flow without regressing it).

**Estimated Time**: 5-6 days.

---

## 3. Cross-Milestone Notes

- **Total estimated time**: ~75-95 developer-days across 15 milestones, assuming sequential execution by one team; Milestones 4 and 17 (Tenant Management, OAuth2/MFA) can run in parallel with the main sequence on a second track since neither depends on nor is depended upon by the AI pipeline (Milestones 3, 5-16).
- **Every milestone's Integration Test Strategy extends the existing `tests/integration/conftest.py` fixtures** (testcontainers Postgres/Redis/Qdrant, migrated-database pattern) rather than inventing a new test harness per module — consistent with Milestone 2's approach.
- **Every milestone adds exactly one Alembic migration** (or explicitly none, for pure-infrastructure milestones 5/6) — no milestone batches multiple unrelated schema changes, keeping `alembic check`/`downgrade` verification cheap and isolated per `DATABASE.md` §8's expand/contract discipline.
- **No milestone modifies Identity's core auth flow** except Milestone 17, and that modification is explicitly flagged as the roadmap's highest-regression-risk item with its own named regression gate.
- Three additive schema gaps were identified while writing this roadmap (mirroring how Milestone 2 found two in the original `DATABASE.md`): `llm_requests`/`ocr_jobs`/`diagrams` all carry a FK to a table (`answers`) that doesn't exist until Milestone 13 — each such FK is explicitly nullable in its owning milestone and populated only once Milestone 13 ships, never requiring a later schema rewrite.

Stopping here. Awaiting approval before implementing Milestone 3.
