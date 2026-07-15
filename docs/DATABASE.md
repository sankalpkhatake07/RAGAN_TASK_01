# Database Architecture
## Study Matrix — AI Doubt Solving Assistant

Version: 2.9.0 · Status: Milestone 11 — AI Intelligence Layer implemented (`memory_items` — reserved since Milestone 0, implemented for the first time; `answers` — the first real FK target for `llm_requests.answer_id`); Milestone 10's Prompt Management Platform tables also shipped (see `ARCHITECTURE.md` §3 for the full current module list)
Supersedes: 2.8.0 (Milestone 10 Prompt Management Platform)

---

## 0h. Changelog (v2.8.0 → v2.9.0, Milestone 11)

| Change | Detail |
|-----|--------|
| `memory_items` table added | Reserved in this document's schema sketch since Milestone 0, implemented for the first time by `app.modules.memory`. Columns: `conversation_id`, `user_id`, `tenant_id` (nullable), `memory_type` (`short_term_turn`/`long_term_summary`), `content`, `role` (nullable — only short-term turns carry one), `sequence_number`, `importance_score` (default `1.0`), `vector_ref` (nullable — reserved for a future semantic-memory embedding write, always `None` this milestone), `expires_at`. Indexes: `(conversation_id, sequence_number)`, `(user_id, memory_type)`, `expires_at` (the cleanup-sweep index this document's original schema sketch already anticipated). |
| `answers` table added | Owned by `app.modules.answer_generation` — the first real FK target for `llm_requests.answer_id` (nullable and FK-less since Milestone 9, documented then as a forward-compatible placeholder for exactly this table). Columns: `conversation_id`, `user_id`, `tenant_id` (nullable), `question_text`, `answer_text`, `formatted_markdown`, `citations` (JSON — embedded `Citation` value objects, no separate `citations` table this milestone, see `RAG_DESIGN.md` §0d), `confidence_score`, `grounding_score`, `guardrail_flags` (JSON), `guardrail_passed`, `model_version_id`/`prompt_version_id`/`llm_request_log_id` (all nullable, FK-less — the same forward-compatible-reference pattern `llm_requests` itself established). Indexes: `(conversation_id, created_at)`, `user_id`. |
| No `roles.permissions` change | This milestone adds no API surface (`Do NOT: Student APIs, Admin APIs` per the milestone brief) — no new permission is needed, the first migration since `0001` that touches zero role rows. |

## 0g. Changelog (v2.7.0 → v2.8.0, Milestone 10)

| Change | Detail |
|-----|--------|
| `prompt_templates` extended | `category` (string, one of `PromptCategory`'s 9 values, default `question_answering`), `target_capability_tags` (JSON array) added (§2/§0e `AI_PLATFORM.md`). |
| `prompt_versions` extended, `required_variables` dropped | `approval_status` (`pending`/`approved`/`rejected`, default `pending`), `approved_by` (nullable UUID), `approved_at` (nullable timestamptz) added. `required_variables` (JSON) — the old flat frozenset column — dropped: superseded entirely by the new `prompt_variables` table, a real schema simplification since no production data existed to migrate, not a compatibility shim. |
| `prompt_variables` table added | Child of `prompt_versions`, FK `prompt_version_id → prompt_versions.id` ON DELETE CASCADE, unique on `(prompt_version_id, name)`; columns `name`, `is_required`, `default_value`, `description`. Not a separate aggregate root — no dedicated repository, loaded/persisted as part of its parent `PromptVersion` (`CODING_STANDARDS.md` §14). |
| `prompt_audit` table added | Structured, prompt-specific history distinct from the platform-wide `audit_logs` table — FK `template_id → prompt_templates.id` ON DELETE CASCADE, nullable `version_id` (FK-less, mirrors the `llm_requests` forward-compatible-reference pattern), `action`, `actor_id`, `previous_status`, `new_status`, `diff` (unified-diff text), indexed on `(template_id, created_at)` for `GET /admin/prompts/{template_id}/history`. |
| `roles.permissions` updated in place | `content_admin` gains `ai_platform:prompts:approve` — its first-ever non-empty permission grant — via an `UPDATE` in migration `0010_prompt_registry_platform`; `platform_admin` inherits it and its row is updated too (same pattern as every prior permission-adding migration). |

## 0f. Changelog (v2.5.0 → v2.6.0, Milestone 7)

| Change | Detail |
|-----|--------|
| Retrieval tables added | `search_queries`, `retrieval_logs` (§2e/§3) — every hybrid search is logged for later debugging (`GET /retrieval/debug/{id}`) and aggregate statistics (`GET /retrieval/stats`). |
| `roles.permissions` updated in place | `support_agent` gains `retrieval:debug:view_any` via an `UPDATE` in migration `0007_retrieval_engine`; `platform_admin`'s row is updated too since it inherits every `support_agent` permission, same pattern as `0005`. |
| Real full-text search index added to `chunks` | Migration `0006_chunk_fulltext_search` adds a functional GIN index (`to_tsvector('english', content)`) to chunking's already-existing `chunks` table — the sparse-search leg of hybrid retrieval. Owned by `app.modules.chunking` (declared on `ChunkModel.__table_args__`), added when retrieval — a real consumer — needed it, not speculatively. |
| Embedding payload extended (v1 → v2) | `EMBEDDING_PAYLOAD_VERSION` bumped to 2 — `grade`/`language`/`version`/`parent_chunk_id` added to every Qdrant point's payload (§2d), required for retrieval's metadata filters and parent-child context-assembly merge. |
| Cross-module read capabilities published | `app.modules.chunking` gained two new published application-layer use cases for `app.modules.retrieval` to depend on: `SearchChunksByKeywordUseCase` (the sparse-search leg) and `GetChunksByIdsUseCase` (content hydration for dense-search results, since Qdrant payloads never carry full text). `app.modules.embedding` gained `EmbedQueryUseCase` (embeds a single free-text query using the active `EmbeddingVersion`). All three follow the identical cross-module reuse pattern established since chunking depended on OCR. |

## 0e. Changelog (v2.4.0 → v2.5.0, Milestone 6)

| Change | Detail |
|-----|--------|
| Embedding tables added | `embedding_versions`, `embedding_jobs`, `embeddings` (§2d/§3) — generates vector embeddings from chunking's `chunks` and stores them in Qdrant with full metadata synchronization. |
| `roles.permissions` updated in place | `support_agent` gains `embedding:jobs:view_any` via an `UPDATE` in migration `0005_embedding_generation`; `platform_admin`'s row is updated too since it inherits every `support_agent` permission, same pattern as `0004`. |
| Qdrant actually used for the first time | `app.modules.embedding` is the first module to write real collections/points — one Qdrant collection per `embedding_versions` row (`chunks_v{id}`), with a `chunks_active` alias always pointing at the current active version's collection for zero-downtime cutover. |
| Five embedding providers, one always-available floor | `openai`/`gemini`/`sentence_transformers`/`ollama` (real, optional, lazily-imported adapters) plus `hashing` — a real feature-hashing algorithm, not a stub, and the default provider, playing the role Tesseract plays for OCR: deterministic, dependency-free, testable end-to-end without live network access. |
| `embeddings.chunk_id` no FK | Same cross-module rule `processing_jobs.ocr_job_id` established (Milestone 5) — `chunks` is owned by `app.modules.chunking`; referential validity is enforced at the application layer via chunking's published `GetProcessingJobUseCase`. |

## 0d. Changelog (v2.3.0 → v2.4.0, Milestone 5)

| Change | Detail |
|-----|--------|
| Chunking tables added | `processing_jobs`, `chunks`, `chunk_metadata`, `chunk_relations` (§2c/§3) — converts an OCR job's regions into structured, searchable knowledge units, in preparation for a future embedding-generation milestone (out of scope here). |
| `roles.permissions` updated in place | `support_agent` gains `chunking:jobs:view_any` via an `UPDATE` in migration `0004_document_chunking`; `platform_admin`'s row is updated too since it inherits every `support_agent` permission, same pattern as `0003`. |
| Provider-agnostic token estimation | `chunks.estimated_tokens`/`estimated_words`/`estimated_characters` replace an originally-planned single `token_count_estimate` column — `estimated_tokens` uses a documented ~4-characters-per-token heuristic (`CHARACTERS_PER_TOKEN_ESTIMATE`), not tied to any real tokenizer (no `tiktoken`/SentencePiece dependency). |
| `sequence_number` + `document_sequence` replace `chunk_index` | Both are numerically identical today (no rechunking is implemented yet); the split exists so a future rechunking/versioning milestone needs no schema migration to add lineage tracking across re-chunks of the same source. |
| Extended `chunk_metadata` | `heading_level`, `page_start`, `page_end`, `chunk_type`, `processing_version`, `source_engine` columns added on top of the originally-designed taxonomy fields (`subject`/`chapter`/`topic`/`section`/.../`language`/`difficulty`/`curriculum`/`board`/`grade`). |
| `processing_jobs.document_id` nullable, no FK yet | Same forward-compatible pattern as `ocr_jobs.question_id` (§2b) — the Knowledge Base module that would own `documents` hasn't been implemented. |
| Abstract `QueuePort` introduced | `app.domain.ports.queue_port.QueuePort` (foundation-level) replaces module-specific processing-queue ports (e.g. `OCRProcessingQueuePort`) as the pattern going forward — backed today by `BackgroundTasksQueueAdapter` + a `TaskRegistry`, so a future Celery/RabbitMQ/Arq backend is a pure infrastructure-layer adapter swap with zero application-layer changes. Chunking is the first (and, going forward, only) module to use it; OCR's own port is left as-is (out of this milestone's scope) rather than retrofitted. |

## 0c. Changelog (v2.2.0 → v2.3.0, Milestone 4)

| Change | Detail |
|-----|--------|
| OCR tables added | `ocr_jobs`, `ocr_pages`, `ocr_regions`, `ocr_results` (§2b/§3) — supersedes the single-table, `regions jsonb`-blob placeholder sketch the original ER diagram carried for `ocr_jobs` (never implemented) with a normalized schema; a job's pages and per-region detections are now real, independently-queryable rows. |
| `roles.permissions` updated in place | `support_agent` gains `ocr:jobs:view_any` via an `UPDATE` in migration `0003_ocr_processing`; `platform_admin`'s row is updated too since it inherits every `support_agent` permission (§8's migration strategy note, same pattern as `0002`). |
| Object storage introduced | Raw OCR uploads are the first real use of `ARCHITECTURE.md` §21's Object Storage Architecture — `ObjectStoragePort` (foundation-level: `app.domain.ports.object_storage_port`), with a local-filesystem adapter (dev default) and an S3-compatible adapter, keyed `ocr-uploads/{tenant_id\|"shared"}/{user_id}/{sha256}.{ext}`. |
| Migration numbered `0003`, not `0004` | No `0003` migration existed — a "Knowledge Base Content Ingestion" milestone was designed but never implemented, so this is the actual next migration in sequence despite this being product-numbered "Milestone 4." |

## 0b. Changelog (v2.1.0 → v2.2.0, Milestone 3)

| Change | Detail |
|-----|--------|
| AI Platform tables added | `models`, `model_versions`, `prompt_templates`, `prompt_versions` (§2/§3) — the Model Registry and Prompt Registry `AI_PLATFORM.md` §1/§2 design, previously unimplemented. |
| Feature Flags tables added | `feature_flags`, `feature_flag_assignments` (§2/§3) — the first concrete data behind `ARCHITECTURE.md` §14's design and the `flag:{flag_key}` Redis cache entry in §10, which was previously a documented-but-unused key shape. |
| `audit_logs` ownership corrected | Moved from being implicitly Identity-owned (its ORM model lived in `app.modules.identity.infrastructure.models`) to a foundation-level, platform-wide table (`app.domain.audit_log_entry`, `app.infrastructure.db.audit_log_repository`) — no schema change, table name/columns/indexes are identical; only the owning Python module changed, so that AI Platform and Feature Flags (this milestone's two new modules) can both write to it without importing Identity's internals (CODING_STANDARDS.md §3). |
| `roles.permissions` updated in place | `platform_admin` gains `ai_platform:registry:manage` and `feature_flags:manage` via an `UPDATE` in migration `0002_ai_platform_feature_flags`, since `0001`'s seed was a point-in-time snapshot that doesn't reflect later additions to `ROLE_PERMISSIONS` on its own (§8's migration strategy note). |

## 0a. Changelog (v2.0.0 → v2.1.0, Milestone 2)

Two gaps in the Milestone 0 schema were discovered while implementing Identity & Access and are documented here rather than silently patched — both are additive, not a redesign:

| Gap | Change |
|-----|--------|
| `users` had no lockout/verification tracking | Added `email_verified_at`, `failed_login_attempts`, `locked_until` — needed for FR-2 account lockout and email verification, not designed in enough detail at Milestone 0 to have been specified |
| No table for email-verification/password-reset tokens | Added `email_verification_tokens` and `password_reset_tokens` — same shape as `refresh_tokens` (hashed opaque token, expiry, single-use), which Milestone 0 didn't enumerate at all |
| `user_roles` join table unnamed | The ER diagram's `USERS }o--o{ ROLES` was always implicitly many-to-many; the join table is now named and documented (§2) |

## 0. Changelog (v1.0.0 → v2.0.0)

| Fix | Change |
|-----|--------|
| Multi-tenancy gap | Added `tenants` table; added `tenant_id` FK to `users`, `documents`, `conversations`, `audit_logs` |
| Missing `llm_requests` table | Added, owned by the Multi-LLM Gateway module (ARCHITECTURE.md §3) |
| Missing `sessions` table | Added, distinct from `refresh_tokens` — tracks active login sessions for device/session management and breach-scope revocation |
| Citation schema gap | `citations.chunk_id` now nullable; added nullable `cited_answer_id`; added `no_source_disclosed` boolean; check constraint enforces exactly one is set |
| Redis key inconsistency | Standardized on `session:{user_id}:{conversation_id}` everywhere (MEMORY_ENGINE.md's version — the only one that supports concurrent conversations) |
| Missing embedding version tracking | Added `embedding_model_version` to `chunks` and `memory_items` |
| Token accounting gap | `llm_requests` carries `prompt_tokens`/`completion_tokens`/`total_tokens` in addition to `cost_usd` |

## 1. Storage Overview

| Store | Role |
|-------|------|
| PostgreSQL 16 | System of record: tenants, users, questions/answers, conversations, citations, feedback, admin/audit data |
| Redis 7 | Session cache, short-term memory, rate-limit counters, queue broker (Streams), feature-flag cache |
| Qdrant | Vector storage for RAG document embeddings and long-term semantic memory embeddings |
| Object Storage (S3-compatible) | Raw uploaded images/PDFs, generated diagrams, OCR intermediate artifacts (see ARCHITECTURE.md §Object Storage Architecture) |

## 2. ER Diagram (Core Relational Schema)

```mermaid
erDiagram
    TENANTS ||--o{ USERS : has
    TENANTS ||--o{ DOCUMENTS : owns
    TENANTS ||--o{ CONVERSATIONS : scopes
    USERS ||--o{ CONVERSATIONS : has
    USERS ||--o{ REFRESH_TOKENS : has
    USERS ||--o{ SESSIONS : has
    USERS }o--o{ ROLES : "assigned via USER_ROLES"
    USERS ||--o{ EMAIL_VERIFICATION_TOKENS : has
    USERS ||--o{ PASSWORD_RESET_TOKENS : has
    CONVERSATIONS ||--o{ QUESTIONS : contains
    QUESTIONS ||--|| ANSWERS : produces
    QUESTIONS ||--o| OCR_JOBS : "may have"
    ANSWERS ||--o{ CITATIONS : cites
    ANSWERS ||--o{ DIAGRAMS : includes
    ANSWERS ||--o{ FEEDBACK : receives
    ANSWERS ||--o{ LLM_REQUESTS : "generated by"
    ANSWERS ||--o{ CITATIONS : "cited by (cross-answer)"
    DOCUMENTS ||--o{ CHUNKS : "split into"
    CHUNKS ||--o{ CITATIONS : "referenced by"
    USERS ||--o{ MEMORY_ITEMS : owns
    USERS ||--o{ AUDIT_LOGS : "acts in"
    TENANTS ||--o{ AUDIT_LOGS : scopes

    TENANTS {
        uuid id PK
        text name
        text slug UK
        text plan_tier
        text status
        timestamptz created_at
    }
    USERS {
        uuid id PK
        uuid tenant_id FK "nullable: null = direct consumer, not institutional"
        text email UK
        text password_hash "nullable: OAuth-only users"
        text display_name
        text status "pending_verification|active|locked|disabled"
        timestamptz email_verified_at "nullable, Milestone 2"
        int failed_login_attempts "Milestone 2, default 0"
        timestamptz locked_until "nullable, Milestone 2"
        timestamptz created_at
        timestamptz updated_at
    }
    ROLES {
        uuid id PK
        text name UK
        jsonb permissions
    }
    USER_ROLES {
        uuid user_id FK
        uuid role_id FK
        timestamptz assigned_at
    }
    REFRESH_TOKENS {
        uuid id PK
        uuid user_id FK
        uuid session_id FK
        text token_hash
        timestamptz expires_at
        boolean revoked
    }
    EMAIL_VERIFICATION_TOKENS {
        uuid id PK
        uuid user_id FK
        text token_hash UK
        timestamptz expires_at
        timestamptz used_at "nullable: single-use"
    }
    PASSWORD_RESET_TOKENS {
        uuid id PK
        uuid user_id FK
        text token_hash UK
        timestamptz expires_at
        timestamptz used_at "nullable: single-use"
    }
    SESSIONS {
        uuid id PK
        uuid user_id FK
        text device_label
        text ip_address
        text user_agent
        timestamptz created_at
        timestamptz last_seen_at
        timestamptz revoked_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        uuid tenant_id FK "denormalized from users.tenant_id for partition/filter locality"
        text title
        text status
        timestamptz created_at
        timestamptz last_active_at
    }
    QUESTIONS {
        uuid id PK
        uuid conversation_id FK
        text raw_text
        text source_type
        uuid ocr_job_id FK
        text status "queued|processing|completed|failed"
        timestamptz created_at
    }
    OCR_JOBS {
        uuid id PK
        uuid question_id FK
        text status
        text engine_used
        numeric confidence
        text storage_ref
        jsonb regions
        timestamptz created_at
        timestamptz completed_at
    }
    ANSWERS {
        uuid id PK
        uuid question_id FK
        text content
        text status "processing|streaming|completed|failed"
        timestamptz created_at
        timestamptz completed_at
    }
    LLM_REQUESTS {
        uuid id PK
        uuid answer_id FK
        text provider
        text model
        text model_version
        int prompt_tokens
        int completion_tokens
        int total_tokens
        numeric cost_usd
        numeric latency_ms
        text routing_reason
        text status
        timestamptz created_at
    }
    CITATIONS {
        uuid id PK
        uuid answer_id FK
        uuid chunk_id FK "nullable"
        uuid cited_answer_id FK "nullable, self-referential to ANSWERS"
        boolean no_source_disclosed
        text source_title
        text source_locator
        numeric relevance_score
    }
    DIAGRAMS {
        uuid id PK
        uuid answer_id FK
        text diagram_type
        text storage_ref
        timestamptz created_at
    }
    FEEDBACK {
        uuid id PK
        uuid answer_id FK
        uuid user_id FK
        text sentiment
        text comment
        timestamptz created_at
    }
    DOCUMENTS {
        uuid id PK
        uuid tenant_id FK "nullable: null = shared/global knowledge base"
        text title
        text subject
        text grade_level
        int version
        text status
        timestamptz ingested_at
    }
    CHUNKS {
        uuid id PK
        uuid document_id FK
        int sequence_no
        text content
        uuid embedding_ref
        text embedding_model_version
        jsonb metadata
    }
    MEMORY_ITEMS {
        uuid id PK
        uuid user_id FK
        text memory_type
        text content
        uuid embedding_ref
        text embedding_model_version
        numeric importance_score
        timestamptz expires_at
        timestamptz created_at
    }
    AUDIT_LOGS {
        uuid id PK
        uuid tenant_id FK "nullable"
        uuid actor_id FK
        text action
        text target_type
        uuid target_id
        jsonb metadata
        timestamptz created_at
    }
```

## 2a. AI Platform & Feature Flags Tables (Milestone 3)

Added alongside the core schema above rather than folded into the main ER diagram, to keep that diagram scoped to the request-serving domain model (users/conversations/questions/answers) it was originally drawn around. Both table groups are platform-wide (no `tenant_id`) — registries and flags are operator-configured, not per-tenant data.

```mermaid
erDiagram
    MODELS ||--o{ MODEL_VERSIONS : has
    PROMPT_TEMPLATES ||--o{ PROMPT_VERSIONS : has
    FEATURE_FLAGS ||--o{ FEATURE_FLAG_ASSIGNMENTS : has

    MODELS {
        uuid id PK
        text name
        text provider
        jsonb capability_tags
        timestamptz created_at
    }
    MODEL_VERSIONS {
        uuid id PK
        uuid model_id FK
        text version_label
        numeric cost_per_1k_tokens
        text status "shadow|canary|active|deprecated"
        timestamptz promoted_at "nullable"
        timestamptz created_at
    }
    PROMPT_TEMPLATES {
        uuid id PK
        text key UK
        text description
        timestamptz created_at
    }
    PROMPT_VERSIONS {
        uuid id PK
        uuid template_id FK
        text version_label
        text body
        jsonb required_variables
        text status "shadow|canary|active|deprecated"
        timestamptz promoted_at "nullable"
        timestamptz created_at
    }
    FEATURE_FLAGS {
        uuid id PK
        text key UK
        text description
        boolean default_enabled
        timestamptz created_at
        timestamptz updated_at
    }
    FEATURE_FLAG_ASSIGNMENTS {
        uuid id PK
        uuid flag_id FK
        text targeting_key
        boolean enabled
    }
```

- `model_versions.status`/`prompt_versions.status` follow the same four-state rollout lifecycle (`AI_PLATFORM.md` §0c) — model versions may have multiple simultaneously-`active` rows per model (routing/failover); prompt versions are constrained to at most one `active` row per `template_id`, enforced at the application layer (no CHECK constraint, since it requires cross-row validation SQL alone can't express as cleanly as the existing `PromotePromptVersionUseCase` transaction does).
- `feature_flag_assignments` has no independent repository — it is loaded/saved as part of its parent `feature_flags` row (one aggregate, one repository, `CODING_STANDARDS.md` §14), never queried standalone.

## 2b. OCR Tables (Milestone 4)

```mermaid
erDiagram
    OCR_JOBS ||--o{ OCR_PAGES : has
    OCR_PAGES ||--o{ OCR_REGIONS : has
    OCR_JOBS ||--o| OCR_RESULTS : produces

    OCR_JOBS {
        uuid id PK
        uuid tenant_id "nullable"
        uuid user_id
        uuid question_id "nullable, no FK yet -- questions doesn't exist"
        text status "queued|processing|completed|degraded|failed"
        text source_file_type
        text source_storage_key
        text source_mime_type
        int source_file_size_bytes
        text source_sha256_hash
        text hint_subject "nullable"
        numeric overall_confidence "nullable"
        text language_detected "nullable"
        jsonb engine_used
        jsonb warnings
        int retry_count
        int max_retries
        text error_message "nullable"
        int pages_total "nullable"
        int pages_completed
        timestamptz cancelled_at "nullable"
        timestamptz completed_at "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    OCR_PAGES {
        uuid id PK
        uuid ocr_job_id FK
        int page_number
        int width_px
        int height_px
        timestamptz created_at
    }
    OCR_REGIONS {
        uuid id PK
        uuid ocr_page_id FK
        text region_type
        text text "nullable"
        jsonb bounding_box
        numeric confidence
        int reading_order
        text engine_used
        timestamptz created_at
    }
    OCR_RESULTS {
        uuid id PK
        uuid ocr_job_id FK UK
        text full_text
        numeric overall_confidence
        text language "nullable"
        int page_count
        int region_count
        jsonb warnings
        timestamptz created_at
    }
```

- `ocr_jobs.status` reuses the foundation `ProcessingStatus` enum (`app.domain.enums`), extended in this milestone with `degraded` — a job that completed with usable output but below the confidence threshold on some page, distinct from `failed` (no usable output after retries are exhausted). There is no separate `cancelled` status value; cancellation is `cancelled_at` (a timestamp, matching the `sessions.revoked_at`/`refresh_tokens.revoked` convention already established), and only ever set while `status = queued`.
- `ocr_jobs.question_id` has no foreign-key constraint yet — `questions` doesn't exist (Question Orchestration is a later milestone); it will be backfilled with a real FK once that table exists, matching `OCR_DESIGN.md`'s original design intent (`QUESTIONS ||--o| OCR_JOBS`).
- `ocr_results` is 1:1 with `ocr_jobs` (unique FK) — a clean "give me the finished output" query target, deliberately separate from the job's own progress/retry bookkeeping row.
- Superseded design: the original ER diagram's placeholder `OCR_JOBS` entity (a single table with a `regions jsonb` blob column, never implemented) is retired in favor of this normalized four-table schema.

## 2c. Chunking Tables (Milestone 5)

```mermaid
erDiagram
    PROCESSING_JOBS ||--o{ CHUNKS : produces
    CHUNKS ||--o| CHUNK_METADATA : describes
    CHUNKS ||--o{ CHUNK_RELATIONS : "from/to"

    PROCESSING_JOBS {
        uuid id PK
        uuid tenant_id "nullable"
        uuid ocr_job_id "no FK -- cross-module, OCR owns ocr_jobs"
        uuid document_id "nullable, no FK yet -- documents doesn't exist"
        text status "queued|processing|completed|degraded|failed"
        text chunking_strategy "recursive|sliding_window|semantic"
        int retry_count
        int max_retries
        text error_message "nullable"
        int chunks_created
        uuid created_by
        timestamptz cancelled_at "nullable"
        timestamptz completed_at "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    CHUNKS {
        uuid id PK
        uuid processing_job_id FK
        uuid parent_chunk_id FK "nullable, self-referencing"
        int sequence_number "position within this job's output"
        int document_sequence "position across rechunkings; == sequence_number today"
        text content
        text content_hash
        int estimated_tokens "provider-agnostic heuristic, not a real tokenizer"
        int estimated_words
        int estimated_characters
        timestamptz created_at
        timestamptz updated_at
    }
    CHUNK_METADATA {
        uuid id PK
        uuid chunk_id FK UK
        text subject "nullable"
        text chapter "nullable"
        text topic "nullable"
        text section "nullable"
        int heading_level "nullable"
        int page_start "nullable"
        int page_end "nullable"
        text chunk_type "paragraph|heading|formula|table|code_block|list|diagram_reference"
        text language "nullable"
        text difficulty "nullable"
        text curriculum "nullable"
        text board "nullable"
        text grade "nullable"
        text source "default 'ocr'"
        int version "source-content version"
        int processing_version "chunking-algorithm version"
        text source_engine "nullable, comma-joined OCR engine(s)"
        timestamptz processing_timestamp
        timestamptz created_at
    }
    CHUNK_RELATIONS {
        uuid id PK
        uuid from_chunk_id FK
        uuid to_chunk_id FK
        text relation_type "parent_child|sequence|references"
        timestamptz created_at
    }
```

- `processing_jobs.ocr_job_id` has no foreign-key constraint — `ocr_jobs` is owned by a different module (`app.modules.ocr`), and cross-module FKs are avoided per `ARCHITECTURE.md` §3's module-boundary rule; referential validity is enforced at the application layer instead (`SubmitProcessingJobUseCase` calls OCR's published `GetOCRJobUseCase`).
- `processing_jobs.document_id` has no foreign-key constraint yet, same rationale and pattern as `ocr_jobs.question_id` (§2b) — the Knowledge Base module that would own `documents` hasn't been implemented.
- `chunks.parent_chunk_id` is a self-referencing FK (`ON DELETE SET NULL`) — the "Parent-Child Chunking" output structure (design explanation §2) is expressed as this column plus a denormalized `chunk_relations` row of type `parent_child`, not a fifth chunking algorithm.
- `chunks.sequence_number` is unique per `(processing_job_id, sequence_number)` — `document_sequence` is intentionally *not* similarly constrained, since a future rechunking milestone may produce multiple jobs (and therefore multiple `document_sequence` lineages) for the same logical source.
- `chunk_metadata` is 1:1 with `chunks` (unique FK), mirroring `ocr_results`' 1:1-with-`ocr_jobs` pattern (§2b) — narrow, hot `chunks` rows stay separate from wider, less-frequently-queried taxonomy metadata.
- `chunk_relations.relation_type = sequence`/`references` are defined in the `ChunkRelationType` enum but no code path currently inserts them — reserved for a future milestone (adjacent-chunk sequencing beyond `sequence_number` ordering, and cross-reference detection), the same "defined now, populated later" pattern as `OCREngine.TESSERACT` always being available.

## 2d. Embedding Tables (Milestone 6)

```mermaid
erDiagram
    EMBEDDING_VERSIONS ||--o{ EMBEDDING_JOBS : "used by"
    EMBEDDING_VERSIONS ||--o{ EMBEDDINGS : "used by"
    EMBEDDING_JOBS ||--o{ EMBEDDINGS : produces

    EMBEDDING_VERSIONS {
        uuid id PK
        text provider "openai|gemini|sentence_transformers|ollama|hashing"
        text model_name
        int dimension
        bool is_active "at most one true row at a time"
        timestamptz created_at
        timestamptz updated_at
    }
    EMBEDDING_JOBS {
        uuid id PK
        uuid tenant_id "nullable"
        uuid processing_job_id "no FK -- chunking owns processing_jobs"
        uuid embedding_version_id FK
        text status "queued|processing|completed|degraded|failed"
        int total_chunks
        int embedded_count
        int skipped_count
        int retry_count
        int max_retries
        text error_message "nullable"
        uuid created_by
        timestamptz cancelled_at "nullable"
        timestamptz completed_at "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    EMBEDDINGS {
        uuid id PK
        uuid tenant_id "nullable"
        uuid chunk_id "no FK -- chunking owns chunks"
        uuid embedding_job_id FK
        uuid embedding_version_id FK
        uuid qdrant_point_id "the actual Qdrant point ID"
        text content_hash "copy of Chunk.content_hash -- duplicate-detection key"
        text vector_checksum "sha256 of the vector bytes"
        int vector_dimension
        float vector_norm "quality metric"
        timestamptz created_at
        timestamptz updated_at
    }
```

- `embedding_jobs.processing_job_id` has no foreign-key constraint — `processing_jobs` is owned by `app.modules.chunking`, same cross-module rule as `processing_jobs.ocr_job_id` (§2c).
- `embeddings.chunk_id` has no foreign-key constraint, same rationale — `chunks` is owned by `app.modules.chunking`.
- `embedding_jobs.embedding_version_id`/`embeddings.embedding_version_id` are `ON DELETE RESTRICT` — a version with any job or embedding row against it can never be deleted out from under them (versions are meant to be append-only history, matching `AI_PLATFORM.md`'s `ModelVersion`/`PromptVersion` lifecycle philosophy).
- `embeddings` has a unique constraint on `(chunk_id, embedding_version_id)` — the incremental-indexing dedup key (design explanation §4): a chunk is embedded at most once per version.
- `embeddings.content_hash` + `embedding_version_id` is indexed (not unique) — the duplicate-content-detection lookup key: multiple chunks with byte-identical content under the same version each get their own `embeddings`/Qdrant-point row (so retrieval-by-chunk-id always resolves), but only the first pays for an actual provider call; later ones reuse its vector.
- No `documents`/Knowledge-Base-level versioning table exists yet (same gap `chunk_metadata`/`processing_jobs.document_id` already document) — `embedding_versions` versions the *model*, not the *source content*.

## 2e. Retrieval Tables (Milestone 7)

```mermaid
erDiagram
    SEARCH_QUERIES ||--o| RETRIEVAL_LOGS : produces

    SEARCH_QUERIES {
        uuid id PK
        uuid tenant_id "nullable"
        uuid actor_id
        text query_text
        jsonb filters "subject/chapter/topic/grade/language/processing_job_id/version"
        int top_k
        timestamptz created_at
        timestamptz updated_at
    }
    RETRIEVAL_LOGS {
        uuid id PK
        uuid search_query_id FK UK "1:1 with search_queries"
        uuid embedding_version_id "nullable, no FK -- embedding owns embedding_versions"
        int dense_result_count
        int sparse_result_count
        int fused_result_count
        int final_result_count
        float confidence_score
        bool cache_hit
        int latency_ms
        jsonb result_chunk_ids
        timestamptz created_at
        timestamptz updated_at
    }
```

- `retrieval_logs.search_query_id` is unique (1:1 with `search_queries`) — every search produces exactly one log row, mirroring `ocr_results`'/`chunk_metadata`'s "narrow hot row + wider descriptive row" split.
- `retrieval_logs.embedding_version_id` has no foreign-key constraint — `embedding_versions` is owned by `app.modules.embedding`; unlike `embeddings.embedding_version_id` (same-module, `ON DELETE RESTRICT`), this is a cross-module reference and follows the established no-cross-module-FK rule. It is nullable because a fully cache-hit search still logs a result but the pipeline may not have needed to re-resolve the active version.
- `search_queries.filters` is a denormalized JSON snapshot of the request's filters, not a foreign key to any filter-taxonomy table (none exists) — sufficient for `GET /retrieval/debug/{id}` to show exactly what was asked, without needing a join.
- `retrieval_logs.result_chunk_ids` stores the final ranked chunk-ID list as JSON, not a join table — this is an audit/debug log, not a queryable relation; nothing joins against it.
- Additive-only migration: `0006_chunk_fulltext_search` (the GIN index on `chunks`, owned by `app.modules.chunking`) and `0007_retrieval_engine` (these two tables) are separate migrations, since the index change belongs to a different module than the new tables — `DATABASE.md` §8's "one clear owner per migration" convention.

## 3. Table Notes, Indexes, and Constraints

| Table | Key Indexes | Constraints |
|-------|-------------|-------------|
| `tenants` | unique btree on `slug` | `slug` NOT NULL UNIQUE |
| `users` | unique btree on `email`; btree on `(tenant_id, status)` | `email` NOT NULL UNIQUE; `password_hash` nullable (OAuth-only users); `tenant_id` nullable; `failed_login_attempts` default 0 (Milestone 2) |
| `roles` | unique btree on `name` | seeded by migration `0001_identity_and_access` from `permissions.py`'s `ROLE_PERMISSIONS` (single source of truth — the seed data can't drift from the application's own authorization logic) |
| `user_roles` | composite PK `(user_id, role_id)` | FK `user_id → users.id` ON DELETE CASCADE; FK `role_id → roles.id` ON DELETE CASCADE; `assigned_at` NOT NULL |
| `refresh_tokens` | btree on `(user_id, revoked)`; btree on `expires_at` for sweep jobs; btree on `session_id`; unique on `token_hash` | FK `user_id → users.id` ON DELETE CASCADE; FK `session_id → sessions.id` ON DELETE CASCADE |
| `sessions` | btree on `(user_id, revoked_at)`; btree on `last_seen_at` | FK `user_id → users.id` ON DELETE CASCADE |
| `email_verification_tokens` | unique on `token_hash`; btree on `user_id` | FK `user_id → users.id` ON DELETE CASCADE (Milestone 2 — see §0a) |
| `password_reset_tokens` | unique on `token_hash`; btree on `user_id` | FK `user_id → users.id` ON DELETE CASCADE (Milestone 2 — see §0a) |
| `conversations` | btree on `(user_id, last_active_at DESC)`; btree on `(tenant_id, last_active_at DESC)` | FK `user_id → users.id`; FK `tenant_id → tenants.id` |
| `questions` | btree on `conversation_id`; btree on `created_at` (partition key); btree on `status` | FK `conversation_id → conversations.id` |
| `ocr_jobs` | unique on `question_id`; btree on `status` | `confidence` between 0 and 1 |
| `answers` (implemented, Milestone 11 — narrower shape than originally designed here) | btree on `(conversation_id, created_at)`; btree on `user_id` | **Naming note, flagged not silently conflated**: this row originally designed `answers` as `unique on question_id` / FK `question_id → questions.id` — tied to the not-yet-built Question Orchestration flow. Milestone 11's `app.modules.answer_generation` ships a real, differently-shaped `answers` table now (`conversation_id`/`user_id` instead of `question_id`, `citations`/`guardrail_flags` as embedded JSON, `model_version_id`/`prompt_version_id`/`llm_request_log_id` all nullable and FK-less) since no `questions` table exists yet to FK against. A future Question Orchestration milestone reconciling the two is expected, not a silent redesign. |
| `llm_requests` (implemented, Milestone 9) | btree on `(provider, created_at)`; btree on `(model, model_version_id)`; btree on `(tenant_id, created_at)` | `answer_id` remains nullable and FK-less even after Milestone 11's `answers` table shipped — no code path populates it yet (`GenerateCompletionRequest.answer_id` is accepted and forwarded but `answer_generation` doesn't wire it through to `LLMRequestLog` this milestone); `model_version_id`/`prompt_version_id` nullable and FK-less for the same reason as before. Columns: `provider`, `model`, `prompt_tokens`/`completion_tokens`/`total_tokens`, `tokens_estimated`, `cost_usd` (`numeric(12,6)`), `latency_ms`, `status`, `cache_hit`, `fallback_count`, `error_message` |
| `citations` (not implemented — see `RAG_DESIGN.md` §0d) | btree on `answer_id`; btree on `chunk_id`; btree on `cited_answer_id` | Milestone 11 embeds citations as JSON on `answers.citations` instead of a normalized table — no independent lifecycle apart from the answer, the same DDD judgment `FlagAssignment`/`PromptVariable` already established. This row's original design remains the forward reference for if/when citations need independent queryability. |
| `diagrams` | btree on `answer_id` | FK `answer_id → answers.id` |
| `feedback` | btree on `answer_id`; btree on `(user_id, created_at)` | `sentiment` CHECK IN ('up','down','neutral') |
| `documents` | btree on `(tenant_id, subject, grade_level, status)`; unique on `(tenant_id, title, version)` | `version` monotonically increasing per `(tenant_id, title)`; `tenant_id` nullable for shared content |
| `chunks` | btree on `document_id`; GIN index on `metadata` (jsonb_path_ops) for filtered retrieval; btree on `embedding_model_version` | FK `document_id → documents.id` ON DELETE CASCADE |
| `memory_items` (implemented, Milestone 11) | btree on `(conversation_id, sequence_number)`; btree on `(user_id, memory_type)`; btree on `expires_at` for cleanup sweep | `importance_score` between 0 and 1; `vector_ref` nullable (reserved, always `None` this milestone — see `MEMORY_ENGINE.md` §0a) |
| `audit_logs` | btree on `(tenant_id, actor_id, created_at DESC)`; btree on `(target_type, target_id)` | append-only; no UPDATE/DELETE grants at the application role level; foundation-owned (`app.domain.audit_log_entry`), not module-specific — see §0b |
| `models` | unique on `(name, provider)` | Milestone 3 |
| `model_versions` | unique on `(model_id, version_label)` | FK `model_id → models.id` ON DELETE CASCADE; `status` default `shadow`; Milestone 3 |
| `prompt_templates` | unique on `key` | Milestone 3; `category`/`target_capability_tags` added Milestone 10 |
| `prompt_versions` | unique on `(template_id, version_label)` | FK `template_id → prompt_templates.id` ON DELETE CASCADE; `status` default `shadow`; Milestone 3; `approval_status`/`approved_by`/`approved_at` added, `required_variables` dropped Milestone 10 |
| `prompt_variables` (Milestone 10) | unique on `(prompt_version_id, name)` | FK `prompt_version_id → prompt_versions.id` ON DELETE CASCADE; child of `prompt_versions`, no dedicated repository |
| `prompt_audit` (Milestone 10) | btree on `(template_id, created_at)` | FK `template_id → prompt_templates.id` ON DELETE CASCADE; `version_id` nullable and FK-less; append-only |
| `feature_flags` | unique on `key` | Milestone 3 |
| `feature_flag_assignments` | unique on `(flag_id, targeting_key)`; btree on `flag_id` | FK `flag_id → feature_flags.id` ON DELETE CASCADE; Milestone 3 |
| `ocr_jobs` | btree on `(user_id, status)`; btree on `(tenant_id, source_sha256_hash)` for dedup lookups | `question_id` nullable, no FK yet; Milestone 4 |
| `ocr_pages` | unique on `(ocr_job_id, page_number)` | FK `ocr_job_id → ocr_jobs.id` ON DELETE CASCADE; Milestone 4 |
| `ocr_regions` | btree on `ocr_page_id` | FK `ocr_page_id → ocr_pages.id` ON DELETE CASCADE; Milestone 4 |
| `ocr_results` | unique on `ocr_job_id` | FK `ocr_job_id → ocr_jobs.id` ON DELETE CASCADE; Milestone 4 |
| `processing_jobs` | btree on `(created_by, status)`; btree on `ocr_job_id` | `ocr_job_id`/`document_id` no FK (cross-module/not-yet-built); Milestone 5 |
| `chunks` | unique + btree on `(processing_job_id, sequence_number)`; btree on `parent_chunk_id` | FK `processing_job_id → processing_jobs.id` ON DELETE CASCADE; FK `parent_chunk_id → chunks.id` ON DELETE SET NULL; Milestone 5 |
| `chunk_metadata` | unique on `chunk_id` | FK `chunk_id → chunks.id` ON DELETE CASCADE; Milestone 5 |
| `chunk_relations` | btree on `from_chunk_id`; btree on `to_chunk_id`; unique on `(from_chunk_id, to_chunk_id, relation_type)` | FK `from_chunk_id`/`to_chunk_id → chunks.id` ON DELETE CASCADE; Milestone 5 |
| `embedding_versions` | btree on `is_active` | Milestone 6 |
| `embedding_jobs` | btree on `(created_by, status)`; btree on `processing_job_id` | FK `embedding_version_id → embedding_versions.id` ON DELETE RESTRICT; `processing_job_id` no FK (cross-module); Milestone 6 |
| `embeddings` | unique + btree on `(chunk_id, embedding_version_id)`; btree on `(content_hash, embedding_version_id)`; btree on `embedding_job_id` | FK `embedding_job_id → embedding_jobs.id` ON DELETE CASCADE; FK `embedding_version_id → embedding_versions.id` ON DELETE RESTRICT; `chunk_id` no FK (cross-module); Milestone 6 |
| `chunks` (index addition only) | + functional GIN index `ix_chunks_content_fts` on `to_tsvector('english', content)` | Added by migration `0006_chunk_fulltext_search` (owned by `app.modules.chunking`, not a new table); Milestone 7 |
| `search_queries` | btree on `(actor_id, created_at)` | Milestone 7 |
| `retrieval_logs` | unique + btree on `search_query_id`; btree on `created_at` | FK `search_query_id → search_queries.id` ON DELETE CASCADE; `embedding_version_id` no FK (cross-module); Milestone 7 |

## 4. Partitioning

- `questions`, `answers`, `audit_logs`, and `analytics_events` are all range-partitioned by month on their respective timestamp column, to bound index size and simplify retention/archival — consolidated here as the single partitioning policy covering every high-volume append table (previously `analytics_events` partitioning was only mentioned in §17 without being tied to this policy).
- Partition creation automated via a scheduled maintenance job (pg_partman or equivalent), owned by the platform **Scheduler** (ARCHITECTURE.md §Background Scheduler); old partitions detached and archived rather than deleted in place.

## 5. Sharding

- PostgreSQL: not sharded at v1 (single primary + read replicas suffices under target load). With `tenant_id` now present on every tenant-scoped table (§0, §2) and no cross-tenant foreign keys, a future move to Citus-style sharding by `tenant_id` (institutional customers) or `user_id` (direct-consumer accounts without a tenant) is additive, not a schema rewrite.
- Qdrant: collections partitioned logically by `subject` (shared knowledge base) and by `tenant_id` payload field (institutional deployments) to bound per-query search space; physically sharded across nodes once a collection exceeds the configured vector-count threshold (see §9). `tenant_id` in the Qdrant payload is now sourced directly from the relational `tenant_id` columns above rather than being an ungrounded field (fixes the inconsistency flagged in `READINESS_REPORT.md` §1.3).

## 6. Archiving & Soft Delete

- User-facing deletable entities (`conversations`, `questions`, `memory_items`) use a `deleted_at` (soft delete) column; hard-deleted only by a scheduled purge job after the retention window (see §21 Data Retention Policy), or immediately on a verified GDPR/CCPA erasure request.
- `documents` use `status = 'retired'` rather than deletion, preserving citation integrity for historically generated answers; retired documents are excluded from retrieval queries but remain resolvable for citation lookups.
- `sessions`/`refresh_tokens` use `revoked`/`revoked_at` rather than deletion, preserving an audit trail of session history for security investigations.
- Detached partitions from §4 are archived to cold object storage before physical drop.

## 7. Audit Tables

- `audit_logs` is the single append-only audit table for all admin/mutating actions platform-wide, now tenant-scoped via `tenant_id` (see FR-13/FR-17, SECURITY.md).
- Every write to `documents`, `roles`, user role assignment, tenant configuration, or quota configuration produces a corresponding `audit_logs` row within the same transaction (outbox pattern for any cross-service propagation).

## 8. Migration Strategy & Database Versioning

- Alembic manages all PostgreSQL schema migrations; migrations are additive-first (expand/contract pattern): add new columns/tables nullable → backfill → switch application reads/writes → drop old columns in a later migration.
- The `tenant_id` backfill (this revision) follows this exact pattern: columns added nullable → existing single-tenant data backfilled with `tenant_id = NULL` (direct-consumer) → application code updated to require/populate `tenant_id` for new institutional signups → no destructive drop needed since `NULL` is a permanent, valid state (direct consumers).
- Every migration is reversible (`downgrade()` implemented) and reviewed for lock duration on large tables (`questions`, `answers`); heavy migrations use `CONCURRENTLY` index builds and batched backfills.
- Qdrant collection schema changes (new payload fields, distance metric changes, embedding model upgrades) are versioned via a new collection + background reindex + alias swap, avoiding in-place breaking changes.

## 9. PostgreSQL Optimization

- Connection pooling via PgBouncer (transaction mode) in front of the primary and each read replica.
- Async SQLAlchemy 2.0 engine with statement-level timeouts to prevent runaway queries from exhausting the pool.
- Read replicas serve analytics, history listing, and admin reporting; the primary serves writes and consistency-sensitive reads (auth, active session).
- `EXPLAIN ANALYZE`-driven index review as part of the PR checklist for any new query against `questions`, `answers`, `chunks`, or `llm_requests`.

## 10. Redis Usage

| Key Space | Purpose | TTL |
|-----------|---------|-----|
| `session:{user_id}:{conversation_id}` | Active conversation short-term memory (canonical key — see Changelog §0) | Sliding, 24h idle |
| `ratelimit:{tier}:{key}` | Sliding-window rate limit counters | Matches policy window |
| `auth:refresh:{token_id}` | Refresh token session metadata | = token lifetime |
| `auth:session:{session_id}` | Active session liveness cache (mirrors `sessions.last_seen_at` for fast reads) | 5 min, refreshed on activity |
| `cache:chunk:{chunk_id}` | Hot knowledge chunk read-through cache | 15 min, invalidated on re-ingestion |
| `cache:rerank:{query_hash}` | Cross-encoder re-rank result cache (RAG_DESIGN.md §4) | 10 min |
| `flag:{flag_key}` | Feature flag evaluation cache — implemented Milestone 3 (`app.modules.feature_flags.infrastructure.redis_feature_flag_adapter.RedisFeatureFlagAdapter`); caches the whole flag (default + every targeting-key assignment) as one JSON value, not one key per `(flag, targeting_key)` pair | 30s, actively invalidated on every admin write (`FeatureFlagPort.invalidate`) — the 30s TTL is a staleness ceiling for any invalidation that's missed, not the primary consistency mechanism |
| `stream:ocr-jobs`, `stream:ingestion`, `stream:memory`, `stream:*.dlq` | Redis Streams queues for background workers, each with a paired dead-letter stream | N/A (consumer-group managed) |
| `provider:health:{provider}` | Multi-LLM Gateway health status | 10s, refreshed by health checker |

## 11. Qdrant Collections

| Collection | Vector Source | Payload/Metadata | Notes |
|------------|----------------|-------------------|-------|
| `chunks_v{embedding_version_id}` (implemented, Milestone 6) | `app.modules.chunking` chunk content, embedded via `app.modules.embedding` | `payload_version`, `chunk_id`, `processing_job_id`, `ocr_job_id`, `tenant_id` (nullable), `content_hash`, `sequence_number`, `document_sequence`, `chunk_type`, `subject`, `chapter`, `section`, `topic`, `page_start`, `page_end` — see `RAG_DESIGN.md` §0a for the delta against this table's original `kb_chunks_v{n}` sketch | One collection per `embedding_versions` row; the `chunks_active` alias always points at the current active version's collection for zero-downtime cutover (`QdrantCollectionManager.swap_active_alias`) |
| `memory_semantic` (design-only) | Long-term memory item embeddings | `user_id`, `memory_type`, `importance_score`, `created_at`, `embedding_model_version` | Filtered by `user_id` on every query (hard tenant/user isolation) — not yet implemented |

- Distance metric: cosine similarity (`models.Distance.COSINE`, matches this section's original design) for the implemented `chunks_v{embedding_version_id}` collection.
- Payload indexes on query-time filter fields are not yet created (no query-time retrieval path exists yet — Milestone 6 is embedding generation and indexing only, not retrieval); revisit once a retrieval milestone actually issues filtered queries.
- Retrieval-time `tenant_id` filtering (as this section originally described for `kb_chunks_v{n}`) is not yet implemented — the payload carries `tenant_id` today so a future retrieval milestone can filter on it without a re-index.

## 12. Metadata Design

- Every chunk/memory payload carries enough metadata to filter without a join back to PostgreSQL on the hot path: subject, grade level, tenant, source document version, embedding model version, and a citation-resolvable `chunk_id`/`memory_item_id`.
- PostgreSQL remains the source of truth for the metadata; Qdrant payload is a denormalized, eventually-consistent projection updated on ingestion/update.

## 13. Conversation Storage

- `conversations` + `questions` + `answers` form the durable transcript; short-term working memory during an active session lives in Redis (keyed `session:{user_id}:{conversation_id}`, §10) and is flushed/summarized into PostgreSQL/long-term memory asynchronously (see MEMORY_ENGINE.md).

## 14. Embedding Storage

- Raw vectors live only in Qdrant; PostgreSQL stores an `embedding_ref` (Qdrant point ID) plus an `embedding_model_version` alongside the source row (`chunks`, `memory_items`) to keep the relational schema stable across embedding-model changes and to make a partially-migrated state (some rows re-embedded, some not) explicitly queryable during a model upgrade rollout — this closes the gap flagged in `READINESS_REPORT.md` §3 ("Embedding").

## 15. Citation Storage

- `citations` links an `answer_id` to **one of**: a `chunk_id` (knowledge-base source), a `cited_answer_id` (a prior curated answer, self-referential FK to `answers`), or `no_source_disclosed = true` (explicit model-generated-without-source disclosure per FR-5/BG-2). The database-level CHECK constraint (§3) makes this contract impossible to violate at the data layer, not just at the application layer.
- Denormalized `source_title`/`source_locator` snapshot ensures citations remain valid and human-readable even if the source document or answer is later retired or re-versioned.

## 16. Prompt Storage

- Prompt templates are versioned artifacts managed by the **Prompt Registry** (see `AI_PLATFORM.md` §Prompt Registry) — not database rows, per the "never hardcode prompts inline in business logic" rule. The resolved template version and model version are recorded on `llm_requests.model_version` and a `prompt_version` field in the same table for reproducibility and A/B analysis.

## 17. Analytics Storage

- `analytics_events` (append-only, partitioned by month per the consolidated policy in §4) captures interaction-level events (question submitted, answer generated, feedback given, provider used, latency, cost, tokens).
- Materialized views (refreshed on a schedule owned by the Scheduler, ARCHITECTURE.md) aggregate daily/weekly usage, provider cost, token consumption, and answer-quality signals for the Analytics API (see API_SPEC.md); heavy aggregation reads are served from replicas, never the primary.

## 18. Performance Optimization

- Hot-path queries (auth lookup, active conversation fetch) are covered by dedicated indexes and served from the primary with sub-10ms target latency.
- Analytics/history queries are replica-served and/or pre-aggregated via materialized views to keep them off the write-critical path.
- Qdrant queries use payload pre-filtering (not post-filtering, including the new `tenant_id` filter) to keep vector search recall/latency predictable as collections grow.

## 19. Backup Strategy

See consolidated infrastructure-wide Backup & DR strategy in `ARCHITECTURE.md` §Backup Strategy & Disaster Recovery for the object-storage and Qdrant-specific mechanics. PostgreSQL-specific detail:

- Continuous WAL archiving + nightly full base backup; retained per compliance policy (see SECURITY.md, §21 Data Retention Policy below).
- Backups are tenant-inclusive (a single backup covers all tenants); tenant-level export/erasure for GDPR/CCPA/FERPA is handled via targeted row-level export/delete jobs, not backup restoration.

## 20. Recovery Strategy

- Target RPO ≤ 15 minutes (via WAL shipping), RTO ≤ 1 hour for core relational data, validated by a documented, periodically-tested restore runbook (see `ARCHITECTURE.md` §Backup Strategy & Disaster Recovery).
- Qdrant recovery via latest snapshot restore + replay of ingestion events since snapshot (ingestion jobs are idempotent and replayable from `documents`/object storage source).

## 21. Data Retention Policy

| Data Category | Retention | Trigger for Deletion |
|----------------|-----------|------------------------|
| `conversations`/`questions`/`answers` | 24 months post-last-activity (student accounts); institutional tenants may configure a shorter policy via `tenants` config | Scheduled sweep job + immediate on verified erasure request |
| `memory_items` | 12 months post-last-retrieval-hit (MEMORY_ENGINE.md §11) | Scheduled sweep job |
| `audit_logs` | 7 years (SOC2/FERPA evidentiary requirement) | Never auto-deleted within window; archived to cold storage after 1 year |
| `sessions`/`refresh_tokens` | 90 days post-revocation/expiry | Scheduled sweep job |
| `analytics_events` | 36 months, then aggregated-only (raw events dropped, materialized rollups retained indefinitely) | Scheduled sweep job |
| Raw uploaded images/PDFs (Object Storage) | 90 days, then deleted (OCR output/citations persist independently in PostgreSQL) | Lifecycle policy (ARCHITECTURE.md §Object Storage Architecture) |
| `documents` (knowledge base) | Retained indefinitely while `status != 'retired'`; retired versions retained 7 years for citation integrity, then archived | Manual retirement + scheduled archival |

This table is the canonical source for all "how long is X kept" questions; `SECURITY.md` §12 (Compliance) references this section rather than restating retention periods.
