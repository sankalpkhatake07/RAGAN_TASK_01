# System Architecture
## Study Matrix — AI Doubt Solving Assistant

Version: 2.8.0 · Status: Milestone 12 — Student & Admin Platform: every user-facing API now implemented
Supersedes: 2.7.0 (Milestone 9 Enterprise Multi-LLM Gateway; Milestones 10/11 extended `ai_platform` and added `answer_generation`/`citation`/`memory` in place without an `ARCHITECTURE.md` update, per their own closing instructions)

---

## 0h. Changelog (v2.7.0 → v2.8.0, Milestone 12)

Seven new modules close every remaining "referenced but not built" gap in this codebase's module list — `questions`, `knowledge_base`, `curriculum`, `analytics`, and `notifications` are new; `ai_platform` and `identity` gained narrow published extensions (`resolve_active_prompt_use_case`, `prompt_metrics_use_case`, `admin_directory_use_cases`) rather than new modules, since they deepen modules that already own the relevant concern.

| Module | Owns | Architectural note |
|---|---|---|
| `questions` | `questions`, `question_feedback` | The first real caller connecting Retrieval (M7), Memory (M11), and Answer Generation (M11) — each existed as an independently-tested capability with no orchestrating caller until now. `AskDoubtUseCase`/`GetQuestionUseCase` compose across more module boundaries than any prior use case in this codebase, entirely through each owning module's own published `api/dependencies.py` providers (`questions.api.dependencies`'s own docstring documents this as a deliberate "composition across module boundaries" pattern, not an exception to CODING_STANDARDS.md §3). |
| `knowledge_base` | `documents` | Closes the `documents` table gap `RAG_DESIGN.md`/`DATABASE.md` referenced since Milestone 0; `chunking.ProcessingJob.document_id` has been nullable/FK-less specifically for this integration since Milestone 5. Reuses the identical "poll triggers next stage" pattern `questions` established for OCR→chunking, not a new orchestration mechanism. |
| `curriculum` | `curriculum_nodes` | Subject/Chapter/Topic Management modeled as **one** hierarchical entity (a `node_type` discriminator on a self-referential `parent_id` tree), not three separate modules — all three tiers share an identical CRUD shape with no independent lifecycle difference (CODING_STANDARDS.md §14's aggregate-boundary judgment), a deliberate and flagged scope decision. |
| `analytics` | *(no tables — pure composition)* | Every one of its 10 metrics is a thin wrapper reusing an already-published stats use case from the module that owns the underlying table (`llm_gateway.GetUsageStatsUseCase`, `retrieval.SearchStatisticsUseCase`, `embedding.CollectionStatsUseCase`) or a new narrow extension to a module that had no stats method yet (`ocr`, `ai_platform`, `memory`, `questions`) — no cross-module ORM access anywhere in this module. |
| `notifications` | `notification_logs` | Real Email (a documented, honest logging stub, mirroring `identity.LoggingEmailSender`) and Webhook (a real HTTP POST via `httpx`, a core dependency since Milestone 9) delivery, with a persisted delivery-audit trail — a failed webhook is recorded, not silently dropped. The first real trigger point: `AskDoubtUseCase` fires a `question_answered` webhook when the caller supplies one. |

**A genuinely new architectural pattern this milestone establishes**: `questions.api.dependencies` composes `Depends` providers across **six** other modules' own `api/dependencies.py` files (`ai_platform`, `answer_generation`, `citation`, `llm_gateway`, `memory`, `ocr`, `retrieval`) rather than any module reaching into another's internals — every dependency provider function is reused verbatim, never reconstructed. This is the same "narrow, published, additive extension through the module's existing seam" discipline every milestone since M5 has followed, just applied at a larger scale than any single prior module needed.

**Scope decisions** (all flagged during design, not silently substituted): no SSE streaming for Ask Doubt (`llm_gateway.StreamCompletionUseCase` exists but isn't wired in — `API_SPEC.md` §4 documents the correction against the original async-job-plus-stream design); no moderation *action* endpoint for Content Approval (only the review-queue read side); no document-scoped Embedding Refresh endpoint (the existing `POST /embeddings/reindex` from Milestone 6 already covers it).

## 0g. Changelog (v2.6.0 → v2.7.0, Milestone 9)

| Fix | Change |
|-----|--------|
| `Multi-LLM Gateway` module implemented | §3's row is no longer design-only — `app.modules.llm_gateway` provides one provider-neutral `LLMProviderPort` behind which five real adapters (OpenAI, Anthropic, Google Gemini, Azure OpenAI, Ollama) live; the rest of the application never imports a provider SDK directly (this milestone's own stated goal, honored by construction — no other module imports `openai`/`anthropic`/`google.generativeai`/`httpx`-to-Ollama). |
| `CircuitBreaker` promoted from `workflow`-module-private to `app.infrastructure.resilience` | Its second real, independent consumer (per-provider-name breaker state, a separate failure domain from `workflow`'s per-node-name state) — the same "second consumer promotes a class to the foundation" pattern already used for `audit_logs` (Milestone 3). Behavior-preserving relocation; `workflow` updated to import from the new location, no logic changed. |
| `ai_platform` gains a second narrow, published extension | `ListActiveModelVersionsForCapabilityUseCase` — a ranked-list sibling of Milestone 8's single-winner `ResolveActiveModelForCapabilityUseCase`, since `ProviderRouter` needs a full fallback chain, not one resolved candidate. |
| Routing, fallback, retry, and caching are real, distinct, composed components | `ProviderRouter` (5 strategies: manual/capability/cost/latency/priority) → `RetryEngine` (bounded exponential backoff + circuit breaker, wraps one provider call) → the use case's own fallback loop (walks the router's ranked list, advancing past a failed/circuit-open candidate) → `LLMResponseCache` (Redis, `temperature == 0` only). Streaming fallback is scoped to the *initial connection* only — once a chunk has reached the caller, no more fallback/retry happens for that request (would duplicate already-delivered tokens). |
| `llm_requests` table implemented | Cost Tracking + Token Accounting + Latency Tracking (`AI_PLATFORM.md` §4/§5) — one row per logical `generate`/`stream` call, `answer_id` nullable and FK-less (the `answers` table doesn't exist yet, the same forward-compatible-placeholder pattern `ocr_jobs.question_id` established). |
| `httpx` promoted from the dev dependency group to core | `OllamaLLMAdapter` is a plain HTTP call (no SDK) and is now a real runtime dependency, not test-only. |

| Fix | Change |
|-----|--------|
| `Workflow Orchestration` module implemented | §3 gains an explicit "AI Workflow Orchestration" row — `app.modules.workflow` builds a 13-node LangGraph `StateGraph` (Question Received → Question Classification → Query Expansion → Metadata Filtering → Hybrid Retrieval → Re-ranking → Context Compression → Prompt Builder → LLM Router → Response Validation → Citation Assembly → Diagram Decision → Final Formatter) that orchestrates every prior AI module without ever calling an LLM provider — the orchestration *engine*, not answer generation. |
| Own-repository-layer Checkpoint/Trace, not LangGraph's native checkpointer | A deliberate architectural choice: `WorkflowExecutionRepositoryPort`/`WorkflowExecutionStepRepositoryPort` persist a checkpoint and a trace row after every completed node, driven by `astream(..., stream_mode="updates")` — avoids a second psycopg-based DB client alongside the existing SQLAlchemy engine (`langgraph-checkpoint-postgres` would need one); durability comes from the same repository layer every other module uses. |
| Node Factory pattern for cross-cutting resilience | Every node is wrapped (retry with exponential backoff, `asyncio.wait_for` timeout, a per-node-name in-process `CircuitBreaker`, Prometheus metrics) *before* registration with the graph — nodes never implement retry/timeout logic inline. A wrapped node that exhausts retries returns a state update (`errors` appended) rather than raising, so a `hybrid_retrieval` failure routes to `FINAL_FORMATTER` directly via a conditional edge, producing a `DEGRADED` execution instead of crashing the run. |
| `ai_platform` gains one narrow, published extension | `ResolveActiveModelForCapabilityUseCase` — the `llm_router` node's only dependency, resolving (never invoking) an active model version for a capability tag, with a new tie-break policy (cheapest `cost_per_1k_tokens`, then earliest `promoted_at`) since the registry allows multiple simultaneously-`active` versions per capability by design. |
| `langgraph` becomes a core dependency | Declared in `pyproject.toml`'s main dependency group (not an optional/lazily-imported group like the OCR engines or embedding providers) — the graph itself is this milestone's actual deliverable, not a swappable adapter behind a port. |

## 0e. Changelog (v2.4.0 → v2.5.0, Milestone 7)

| Fix | Change |
|-----|--------|
| `Retrieval` module implemented | §3's Knowledge & RAG row's retrieval responsibility is no longer design-only — `app.modules.retrieval` performs hybrid dense+sparse search, RRF fusion, re-ranking, and context assembly over embedded content. The platform's first **synchronous, query-time** module — no `QueuePort`/worker wiring at all. |
| `ReRankerPort` introduced (module-level) | Two real implementations — `LexicalOverlapReRanker` (dependency-free, default) and `CrossEncoderReRanker` (`sentence-transformers`, optional, lazily-imported). |
| Real full-text search added to `chunking` | A GIN index on `chunks.content` (migration `0006_chunk_fulltext_search`) — the sparse-search leg, owned by `app.modules.chunking` since it owns the table, added when retrieval (a real consumer) needed it. |
| Three narrow, published cross-module extensions | `chunking` gained `SearchChunksByKeywordUseCase`/`GetChunksByIdsUseCase`; `embedding` gained `EmbedQueryUseCase` — all published application-layer use cases, the same reuse pattern established since chunking depended on OCR. |

## 0d. Changelog (v2.3.0 → v2.4.0, Milestone 6)

| Fix | Change |
|-----|--------|
| `Embedding Generation & Indexing` module implemented | §3's Knowledge & RAG row's embedding responsibility is no longer design-only — `app.modules.embedding` generates vector embeddings from chunking's `chunks` and indexes them in Qdrant, the platform's first module to actually write Qdrant collections/points. |
| `EmbeddingProviderPort` introduced (module-level) | Five real implementations — `openai`/`gemini`/`sentence_transformers`/`ollama` (optional, lazily-imported) plus `hashing` (`HashingEmbeddingProvider`, this deployment's default — real feature-hashing, no external dependency, the role Tesseract plays for OCR). |
| `QueuePort` gains a second consumer | Embedding reuses Milestone 5's `QueuePort`/`TaskRegistry` unchanged — confirms the abstraction generalizes beyond its first (chunking) consumer, per that milestone's stated intent. |

## 0c. Changelog (v2.2.0 → v2.3.0, Milestone 5)

| Fix | Change |
|-----|--------|
| `Document Processing & Chunking` module implemented | §3's row is no longer design-only — `app.modules.chunking` converts an OCR job's regions into structured, searchable knowledge units (content cleaning, structure detection, three chunking algorithms), preparing content for a future embedding-generation milestone. |
| Abstract `QueuePort` introduced (foundation-level) | `app.domain.ports.queue_port.QueuePort`, backed by `BackgroundTasksQueueAdapter` + `TaskRegistry` — replaces the module-specific processing-queue port pattern (§13's "documented interim implementation" note from Milestone 4) going forward. Chunking is the first consumer; OCR's own `OCRProcessingQueuePort` is left as-is (frozen scope), not retrofitted. This is still an in-process interim implementation, not §13's full platform-wide queue infrastructure — the port abstraction now exists, but no external broker is wired up yet. |

## 0b. Changelog (v2.1.0 → v2.2.0, Milestone 4)

| Fix | Change |
|-----|--------|
| Object Storage Architecture (§21) implemented | `ObjectStoragePort` (foundation-level) has its first two concrete adapters — local filesystem (dev default) and S3-compatible — with the first real consumer (`app.modules.ocr`), matching this section's `{tenant_id\|"shared"}/{owner}/...` key convention. |
| `Ingestion & OCR` module implemented | §3's row is no longer design-only — `app.modules.ocr` implements image/PDF preprocessing, multi-engine (PaddleOCR/EasyOCR/Tesseract) recognition with fallback, and confidence scoring, per `OCR_DESIGN.md` §0a's implementation-status note for the specific scope decisions made. |
| Background processing, scoped honestly | §13's Dead Letter Queue and worker-pool design remains the target platform-wide architecture (`docs/ROADMAP.md` Milestone 5, not yet built); OCR's own background processing (Starlette `BackgroundTasks`, bounded automatic retry, terminal `failed`/`degraded` status as this milestone's DLQ) is a documented interim implementation behind the same conceptual port shape, not a claim that §13's full queue infrastructure now exists. |

## 0a. Changelog (v2.0.0 → v2.1.0, Milestone 3)

| Fix | Change |
|-----|--------|
| Feature Flags had no owning module | §3's module boundary table gains an explicit "Feature Flags" row; `app.modules.feature_flags` provides the first concrete `FeatureFlagPort` adapter (§14 was previously design-only). |
| AI Platform "Data Owned" was aspirational | §3's AI Platform row now reflects what's actually implemented: `models`/`model_versions`/`prompt_templates`/`prompt_versions` (Model & Prompt Registry only — Evaluation Framework/eval run results remain a later milestone, `AI_PLATFORM.md` §0c). |
| `audit_logs` ownership corrected | Relocated from `app.modules.identity` to the foundation layer (`app.domain`, `app.infrastructure.db`) — this table was never really Identity-specific (it isn't listed under Identity's "Data Owned" in §3), and a second module (AI Platform) needing to write to it in this milestone made the mismatch between code structure and this document's own module boundaries concrete enough to fix. |

## 0. Changelog (v1.0.0 → v2.0.0)

| Fix | Change |
|-----|--------|
| Sync/async contradiction | Canonical client-facing contract is now **asynchronous** end-to-end (§7). The old "200 OK with inline answer" sequence is removed; internal orchestration calls remain in-process/synchronous, but nothing about that is client-visible. |
| Missing streaming | Added SSE-based streaming (§7a) as the primary consumption path, with polling as the documented fallback. |
| Missing infrastructure components | Added Dead Letter Queue (§13), Background Scheduler (§13a), Feature Flags (§Feature Flags), Object Storage Architecture (§Object Storage Architecture), CDN (§CDN), consolidated Backup & DR (§Backup Strategy & Disaster Recovery). |
| Missing performance budget | Added §Performance Budget breaking the SRS p95 targets into per-stage allocations. |
| Multi-tenancy | Component/module boundaries and diagrams updated to reflect `tenant_id` as a first-class concept (DATABASE.md §0/§2). |
| AI platform concerns | Model Registry, Prompt Registry, Evaluation Framework, Cost/Token Accounting, Hallucination Metrics, and Safety Validation are now owned by a dedicated cross-cutting document, `AI_PLATFORM.md`, referenced from §8/§20 rather than left implicit. |

## 1. Architectural Style

Clean Architecture + Domain-Driven Design, organized as a set of independently deployable services ("modular monolith at v1, extractable to microservices as load demands"). Each service internally enforces:

```
API Layer (FastAPI routers) 
  → Application/Service Layer (use cases, orchestration)
    → Domain Layer (entities, value objects, domain services — no framework imports)
      → Infrastructure Layer (repositories, external clients, ORM models)
```

Dependency Rule: outer layers depend inward only. Domain has zero knowledge of FastAPI, SQLAlchemy, or any vendor SDK — those are injected via interfaces (ports) defined in the domain/application layer and implemented in infrastructure (adapters).

## 2. Why a Modular Monolith First (Problem / Solution / Trade-offs)

- **Problem:** Premature microservice decomposition adds network-boundary complexity (distributed transactions, service discovery, versioning drift) before load actually requires it.
- **Solution:** Ship as a modular monolith with strict internal module boundaries mirroring the eventual service boundaries (Auth, OCR, RAG, Memory, Diagram, Analytics). Each module owns its own tables/schemas and communicates through in-process interfaces.
- **Benefits:** Simpler operations and deployment at launch; refactor-to-extract is mechanical because boundaries are already clean; lower latency for in-process calls.
- **Trade-offs:** Risk of boundary erosion without discipline; a noisy-neighbor module can affect others until extracted.
- **Alternatives considered:** Full microservices from day one (rejected: too much operational overhead pre-PMF); single unstructured app (rejected: violates BG-3/BG-5 scalability and maintainability goals).
- **Extraction trigger:** A module is extracted into its own deployable service when it needs independent scaling (e.g., OCR under GPU load) or an independent release cadence (e.g., RAG ingestion).
- **Service Registry note:** because this ships on Kubernetes from day one, in-cluster service discovery is provided natively by Kubernetes DNS/Services — no separate service-registry component (e.g., Consul) is needed at this scale, and none is planned unless a future multi-cluster deployment requires cross-cluster discovery.

## 3. Microservice / Module Boundaries

| Module | Responsibility | Data Owned |
|--------|-----------------|------------|
| Identity & Access | Auth (JWT/OAuth2), RBAC/ABAC, session/device management, tenant membership | `users`, `roles`, `sessions`, `refresh_tokens`, `tenants` |
| Ingestion & OCR (implemented, Milestone 4) | Image preprocessing, multi-engine OCR extraction with fallback, confidence scoring | `ocr_jobs`, `ocr_pages`, `ocr_regions`, `ocr_results`, object storage refs |
| Document Processing & Chunking (implemented, Milestone 5) | Content cleaning, structure detection, and intelligent chunking of an OCR job's output into structured, searchable knowledge units | `processing_jobs`, `chunks`, `chunk_metadata`, `chunk_relations` |
| Embedding Generation & Indexing (implemented, Milestone 6) | Vector embedding generation from chunks (five providers behind `EmbeddingProviderPort`) and Qdrant collection/point indexing with alias-based version cutover | `embedding_versions`, `embedding_jobs`, `embeddings`, Qdrant collections |
| Retrieval (implemented, Milestone 7) | Hybrid dense+sparse search (Qdrant + PostgreSQL full-text), Reciprocal Rank Fusion, re-ranking, context assembly — synchronous, query-time, no worker | `search_queries`, `retrieval_logs` |
| AI Workflow Orchestration (implemented, Milestone 8) | LangGraph-based 13-node orchestration pipeline that sequences classification → query expansion → retrieval → re-ranking → context compression → prompt building → model routing → validation → citation assembly → diagram decision, without calling an LLM provider or generating a final answer | `workflow_executions`, `workflow_execution_steps` |
| Knowledge & RAG | Document ingestion, answer generation, citations (chunking/embedding/retrieval are now owned by the three modules above — this row is generation + document-ingestion only) | `documents` |
| Question Orchestration | Assembles retrieval query, drives the end-to-end answer flow (async job + SSE), applies guardrails | `questions`, `answers` |
| Multi-LLM Gateway (implemented, Milestone 9) | Provider abstraction (`LLMProviderPort`, 5 real adapters), capability/cost/latency/priority/manual routing, retry + circuit-breaker + fallback, streaming, response caching, cost/token/latency tracking | `llm_requests` |
| Citation | Resolves retrieved chunks/prior answers to citable sources, formats citation payloads | `citations` |
| Diagram Generation | Produces Mermaid/SVG diagrams from structured answer content | `diagrams` |
| Memory Engine | Session, long-term, and semantic memory read/write | `memory_items`, Redis session store, vector memory collection |
| Feedback & History | User feedback capture, conversation history retrieval/deletion | `feedback`, `conversations` |
| Admin | Knowledge base administration, user/role/tenant management, quotas | admin views over owned data |
| Analytics & Monitoring | Usage rollups, quality signals, cost/token dashboards, health/readiness | `analytics_events`, materialized views |
| AI Platform (cross-cutting) | Model Registry, Prompt Registry (implemented, Milestone 3) — Evaluation Framework, Hallucination Metrics, Safety Validation (design-only) — see `AI_PLATFORM.md` | `models`, `model_versions`, `prompt_templates`, `prompt_versions` |
| Feature Flags | Flag CRUD, per-targeting-key assignment overrides, evaluation caching — see §14 (implemented, Milestone 3) | `feature_flags`, `feature_flag_assignments` |

Every module that owns tenant-scoped data (`users`, `conversations`, `documents`, `audit_logs`) now carries a `tenant_id` column (nullable for direct-consumer, non-institutional users) per DATABASE.md §0/§2. `audit_logs` itself (Milestone 3) is a foundation-owned, platform-wide table (`app.domain.audit_log_entry`) rather than belonging to any single module in this table — every module above that performs admin mutations writes to it via the shared `AuditLogRepository`.

## 4. Component Diagram

```mermaid
flowchart TB
    subgraph Edge
        CDN[CDN - static assets, diagrams]
        LB[Load Balancer / API Gateway]
        WAF[WAF + Rate Limiter]
    end

    subgraph Core Services
        AUTH[Identity & Access]
        OCR[Ingestion & OCR Service]
        ORCH[Question Orchestration]
        RAG[Knowledge & RAG Service]
        LLM[Multi-LLM Gateway]
        CITE[Citation Service]
        DIAG[Diagram Service]
        MEM[Memory Engine]
        FB[Feedback & History]
        ADMIN[Admin Service]
        ANALYTICS[Analytics & Monitoring]
        AIPLAT[AI Platform: Registries + Eval]
        FLAGS[Feature Flag Service]
    end

    subgraph Async
        QUEUE[(Redis Streams / RabbitMQ)]
        DLQ[(Dead Letter Queues)]
        WORKERS[Background Workers]
        SCHED[Background Scheduler]
    end

    subgraph Data
        PG[(PostgreSQL)]
        REDIS[(Redis)]
        VDB[(Qdrant)]
        BLOB[(Object Storage)]
    end

    subgraph External
        LLMP[LLM Providers]
        OAUTH[OAuth2 Providers]
    end

    Client -->|HTTPS| CDN
    Client -->|HTTPS| LB --> WAF --> AUTH
    WAF --> ORCH
    ORCH --> OCR --> BLOB
    ORCH --> RAG --> VDB
    ORCH --> MEM --> REDIS
    ORCH --> LLM --> LLMP
    ORCH --> CITE
    ORCH --> DIAG --> BLOB
    ORCH --> FB
    ORCH --> AIPLAT
    ORCH --> FLAGS
    LLM --> AIPLAT
    AUTH --> OAUTH
    AUTH --> PG
    RAG --> PG
    MEM --> PG
    FB --> PG
    ADMIN --> PG
    ADMIN --> FLAGS
    ANALYTICS --> PG
    OCR -.async.-> QUEUE --> WORKERS --> RAG
    RAG -.async.-> QUEUE
    MEM -.async.-> QUEUE
    QUEUE -.failed after retries.-> DLQ
    SCHED -.triggers.-> WORKERS
    ANALYTICS --> REDIS
    BLOB --> CDN
```

## 5. Clean Architecture Layers (per module)

```mermaid
flowchart LR
    A[API: FastAPI Routers, Pydantic DTOs] --> B[Application: Use Cases / Services]
    B --> C[Domain: Entities, Value Objects, Domain Services, Ports]
    B --> D[Infrastructure: Repositories, ORM Models, External Clients]
    D -.implements.-> C
```

- **Ports** (interfaces) live in Domain/Application (e.g., `LLMProviderPort`, `VectorStorePort`, `OCRClientPort`, `FeatureFlagPort`).
- **Adapters** (implementations) live in Infrastructure (e.g., `OpenAIAdapter`, `QdrantAdapter`, `PaddleOCRAdapter`).
- Application services depend only on ports, enabling test doubles and provider swaps without touching business logic.

## 6. Dependency Flow

- Inbound: `API → Application → Domain`.
- Outbound: `Application → Port (Domain) ← Adapter (Infrastructure)`, wired at composition root (dependency injection container / FastAPI `Depends` graph) at process startup.
- No module imports another module's infrastructure directly; cross-module calls happen through published application-service interfaces or async events.

## 7. Canonical Request Lifecycle (Asynchronous — Authoritative)

**Decision:** the platform is **asynchronous end-to-end from the client's perspective**. A doubt submission never blocks a client connection waiting for OCR + retrieval + generation to finish. This is the single canonical flow; the sequence diagram in v1.0.0 showing a synchronous `200 OK` with the answer inline is retired and must not be treated as authoritative by any other document.

Rationale: OCR fallback chains (OCR_DESIGN.md §9) and RAG re-ranking (RAG_DESIGN.md §4) each carry multi-second tail latency; forcing the client connection to stay open for the full p95 (up to 15s, SRS.md §9) does not scale past low concurrency and gives no way to surface partial progress. Async job creation + SSE streaming (§7a) gives both a responsive UX and a stable server-side concurrency model.

```mermaid
sequenceDiagram
    participant C as Client
    participant GW as API Gateway
    participant AU as Auth
    participant OR as Orchestration
    participant Q as Job Queue
    participant OC as OCR Service
    participant RG as RAG Service
    participant ME as Memory Engine
    participant LM as LLM Gateway
    participant CI as Citation Service
    participant DG as Diagram Service

    C->>GW: POST /v1/questions (image + text, JWT)
    GW->>AU: validate JWT / authorize (incl. tenant scope)
    AU-->>GW: principal + scopes + tenant_id
    GW->>OR: submit doubt
    OR->>Q: enqueue answer-generation job
    OR-->>GW: 202 Accepted {question_id, answer_id, status: "processing"}
    GW-->>C: 202 Accepted

    Note over Q,OR: Background processing (in-process within the worker, not additional client round-trips)
    Q->>OR: dequeue job
    OR->>OC: extract text (if image)
    OC-->>OR: text + confidence + bboxes
    OR->>ME: fetch session + relevant long-term memory
    ME-->>OR: memory context
    OR->>RG: retrieve(query, memory context, tenant_id)
    RG-->>OR: ranked chunks + sources
    OR->>LM: generate(answer | context, memory, routing policy)
    LM-->>OR: streamed tokens
    OR-->>C: SSE: token events (see §7a)
    OR->>CI: resolve citations(chunks/answers used)
    CI-->>OR: citation list
    OR->>DG: generate diagram (optional)
    DG-->>OR: diagram ref (optional)
    OR-->>C: SSE: final event {answer, citations, diagram_ref}
    OR-->>ME: persist turn (async)
```

## 7a. Streaming (SSE) & Polling Fallback

- **Primary path:** once `POST /v1/questions` returns `202 Accepted`, the client opens `GET /v1/questions/{id}/stream` (Server-Sent Events). The Orchestration service pushes events as the background job progresses:
  - `event: token` — incremental answer text as it's generated by the LLM Gateway.
  - `event: citation` — emitted once citations are resolved (after generation completes, per RAG_DESIGN.md §6).
  - `event: diagram` — emitted if a diagram was generated.
  - `event: done` — terminal event; connection closes.
  - `event: error` — terminal event carrying the standard error envelope (API_SPEC.md §1) if the job fails.
- **Reconnection:** SSE `Last-Event-ID` is honored — the server replays any events after the given ID from a short-lived per-answer event log (Redis, TTL = job lifetime + 5 min), so a dropped connection can resume without re-processing the question.
- **Fallback path:** clients that cannot hold an SSE connection (some mobile background states, restrictive proxies) poll `GET /v1/questions/{id}` — this returns the same terminal payload (`status`, `content`, `citations`, `diagram_ref`) once `status` reaches `completed`/`failed`. Polling and streaming are two views of the same underlying job state, never two different code paths in Orchestration.
- **Ingress requirement:** the ingress controller and any WAF/proxy in front of the API must have response buffering disabled and idle-timeout set above the p95 answer-generation budget (§Performance Budget) for the `/stream` route specifically.
- **Why SSE over WebSockets:** the data flow is strictly server→client for a single in-flight answer; WebSockets would only be justified by a bidirectional need (e.g., the *Future Enhancement* "real-time collaborative doubt-solving," SRS.md §13), which is explicitly out of scope for v1. SSE is simpler to operate (plain HTTP, no separate protocol upgrade handling in the WAF) and is revisited only if/when that future enhancement is scheduled.

## 8. AI Pipeline (End-to-End)

```mermaid
flowchart LR
    IN[Doubt Input: image/text] --> PRE[Preprocess: deskew/denoise]
    PRE --> OCRP[OCR Extraction]
    OCRP --> NORM[Normalize + Merge with user text]
    NORM --> RETR[RAG Retrieval: hybrid search + rerank]
    RETR --> CTX[Context Assembly + Compression]
    CTX --> GEN[LLM Generation - streamed]
    GEN --> SAFE[AI Platform: Safety Validation]
    SAFE --> GUARD[Guardrails: hallucination + grounding check]
    GUARD --> CITE2[Citation Attachment]
    CITE2 --> DIAG2[Optional Diagram Generation]
    DIAG2 --> OUT[Final Answer Payload via SSE]
```

Model selection, prompt template resolution, hallucination scoring, and safety classification in this pipeline are all governed by `AI_PLATFORM.md` (Model Registry, Prompt Registry, Evaluation Framework, Hallucination Metrics, Safety Validation) rather than being ad hoc per-call decisions — see `AI_PLATFORM.md` §Integration Points for exactly where each governs a pipeline stage.

## 9. OCR Pipeline

See `OCR_DESIGN.md` for full detail. Summary: `Upload → Preprocess (deskew/denoise/enhance) → Engine Routing (PaddleOCR/EasyOCR/Tesseract/cloud fallback) → Confidence Scoring → Structured Output (regions[] with text, bboxes, tables, equations)`. Runs as an in-process step of the async answer-generation job (§7), not a separate client-facing round trip, unless invoked standalone via `POST /ocr/jobs` (API_SPEC.md §3) for OCR-only use cases (e.g., a future "just transcribe this" feature).

## 10. RAG Pipeline

See `RAG_DESIGN.md` for full detail. Summary: `Ingest (parse/OCR/chunk) → Embed → Store (Qdrant, tenant_id-filtered) → Query-time Hybrid Search (dense + BM25) → Re-rank (cached, with fallback) → Context Compression → Citation Tracking`.

**Orchestration (implemented, Milestone 8)**: `app.modules.workflow`'s `StateGraph` is the concrete implementation of this pipeline's control flow from `Question Received` through `Final Formatter` (see `RAG_DESIGN.md` §8) — it sequences every module above (classification, query expansion, retrieval, re-ranking, context compression, prompt building) plus AI Platform's model routing, but stops short of actually invoking a generation provider. The LLM call itself, and everything downstream of it (response streaming, citation formatting into the final answer), remains a later milestone.

## 11. Memory Pipeline

See `MEMORY_ENGINE.md` for full detail. Summary: `Session turns → Redis (short-term, key: session:{user_id}:{conversation_id}) → async extraction → PostgreSQL + vector memory (long-term) → retrieval-time fusion into prompt context`.

## 12. Diagram Generation Pipeline

```mermaid
flowchart LR
    ANS[Answer draft with structured concepts] --> DETECT[Detect diagram-worthy content - LLM classifier]
    DETECT -->|yes| SPEC[Build diagram spec: nodes/edges/labels]
    SPEC --> RENDER[Render: Mermaid / SVG]
    RENDER --> STORE[Store in Object Storage + diagrams table]
    STORE --> CDNPUSH[Push to CDN]
    CDNPUSH --> REF[Return diagram reference to Orchestration]
    DETECT -->|no| SKIP[Skip]
```

- "Detect diagram-worthy content" is an explicit LLM-based classifier call on the answer draft (previously undefined in v1.0.0) — its latency is budgeted separately (§Performance Budget) since it sits on the critical path only when triggered, and its cost is tracked via `llm_requests` like any other model call.

## 13. Background Workers, Queue Processing, and Dead Letter Queues

- Broker: Redis Streams (default) or RabbitMQ for higher-throughput institutional deployments.
- Worker pool categories: `ocr-workers` (CPU/GPU bound), `ingestion-workers` (RAG document processing), `memory-workers` (long-term memory extraction/compaction), `analytics-workers` (rollups), `eval-workers` (AI_PLATFORM.md evaluation runs).
- Each worker pool scales independently via its own Deployment/HPA, keyed on queue depth (see `DEVOPS.md` §Autoscaling Strategy for the KEDA-based scaler config).
- At-least-once delivery with idempotent consumers (idempotency keys on job records).
- **Dead Letter Queue:** every consumer group has a paired DLQ stream (`stream:{name}.dlq`, DATABASE.md §10). A job is moved to the DLQ after a bounded number of consecutive processing failures (default 5, exponential backoff between attempts). DLQ entries trigger an alert (see `DEVOPS.md` §Monitoring Architecture) and are inspectable/replayable via an admin endpoint (`/admin/dlq`, API_SPEC.md); nothing is silently dropped.

## 13a. Background Scheduler

- A dedicated Scheduler component (implemented as Kubernetes CronJobs for infrastructure-level jobs, and Celery Beat for application-level recurring jobs that need DB/queue access) owns every "runs on a schedule" concern previously left ownerless in v1.0.0:
  - Partition creation/rotation (DATABASE.md §4)
  - Embedding refresh jobs (RAG_DESIGN.md §3)
  - Memory expiry sweep (MEMORY_ENGINE.md §11)
  - Materialized view refresh (DATABASE.md §17)
  - Data retention purge jobs (DATABASE.md §21)
  - Scheduled evaluation runs (`AI_PLATFORM.md` §Evaluation Framework)
- Each scheduled job is itself enqueued onto the standard job queue (§13) rather than executing inline in the scheduler process, so it benefits from the same retry/DLQ semantics as request-triggered jobs.

## 14. Feature Flags

- A feature flag service (self-hostable, e.g., an OpenFeature-compatible provider) gates risky/incremental rollouts: new LLM provider activation, new OCR engine version, new prompt template version, new re-ranker model, and any UI-adjacent behavior toggles.
- Flags are evaluated server-side per request (with `tenant_id`/`user_id` as targeting keys for gradual/cohort rollout) and cached in Redis (`flag:{flag_key}`, DATABASE.md §10, 30s TTL) to keep evaluation off the critical-path latency budget.
- Flag changes are themselves audit-logged (DATABASE.md §7) since they can change system behavior without a code deploy.

## 15. Authentication Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant AU as Identity & Access
    participant OA as OAuth2 Provider
    participant DB as PostgreSQL
    participant R as Redis

    alt Email/Password
        C->>AU: POST /v1/auth/login
        AU->>DB: verify credentials (hashed)
    else OAuth2
        C->>OA: authorize
        OA-->>C: auth code
        C->>AU: POST /v1/auth/oauth/callback
        AU->>OA: exchange code for token
        OA-->>AU: identity claims
    end
    AU->>DB: upsert user + resolve tenant_id (email domain or invite token)
    AU->>DB: create sessions row
    AU->>R: store refresh token session (auth:session:{session_id})
    AU-->>C: access token (JWT, short-lived, includes tenant_id claim) + refresh token
```

## 16. Data Flow (High Level)

```mermaid
flowchart LR
    Client --> API --> Orchestration
    Orchestration --> OCR --> ObjectStorage
    Orchestration --> RAG --> VectorDB
    Orchestration --> Memory --> Redis
    Orchestration --> Memory --> PostgreSQL
    Orchestration --> LLMGateway --> ExternalLLM
    Orchestration --> Analytics --> PostgreSQL
    Orchestration -->|SSE| Client
```

## 17. Caching Strategy

| Cache | Layer | TTL / Invalidation |
|-------|-------|---------------------|
| Session memory | Redis | Sliding TTL (e.g., 24h idle expiry) |
| Hot knowledge chunks | Redis (read-through in front of Qdrant metadata) | Invalidated on document re-ingestion/version bump |
| Cross-encoder re-rank results | Redis (`cache:rerank:{query_hash}`) | 10 min |
| JWT introspection / auth session | Redis | TTL = token lifetime |
| Rate limit counters | Redis (sliding window) | Fixed window/TTL per policy |
| Feature flag evaluations | Redis | 30s |
| LLM provider health status | Redis | Short TTL (seconds), refreshed by health-check loop |
| Diagrams / static assets | CDN edge cache | Long TTL (immutable, content-addressed storage keys); invalidated by key rotation, not purge |

## 18. Scaling Strategy

- Stateless services scale horizontally via Kubernetes HPA on CPU + custom metrics (queue depth, request latency); queue-depth-driven worker pools specifically use KEDA scalers rather than raw HPA custom metrics (see `DEVOPS.md` §Autoscaling Strategy) for more precise queue-based scaling.
- OCR and embedding generation isolated to GPU-enabled node pools, scaled independently from CPU-only API pods.
- Read replicas for PostgreSQL to offload analytics/history reads from the primary write path.
- Qdrant sharded/partitioned by subject or `tenant_id` once collection size crosses defined thresholds (see `DATABASE.md` §5).

## 19. Performance Budget

Breaks the SRS.md §9 end-to-end p95 targets into per-stage allocations so no single stage silently consumes the whole budget (this closes the gap flagged in the readiness review: inline conversation summarization and cross-encoder re-ranking previously had no assigned budget).

| Stage | Text doubt (10s p95 budget) | Image doubt (15s p95 budget) |
|-------|------------------------------|-------------------------------|
| Network + auth + validation | 0.2s | 0.2s |
| OCR (preprocess + engine + fallback chain) | n/a | ≤ 4.0s |
| Session/memory fetch (incl. inline summarization, MEMORY_ENGINE.md §5) | ≤ 0.5s | ≤ 0.5s |
| RAG retrieval (hybrid search + re-rank, cache-hit path faster) | ≤ 2.0s | ≤ 2.0s |
| Context compression | ≤ 0.3s | ≤ 0.3s |
| LLM generation (time-to-first-token counted here; full generation continues streaming after budget) | ≤ 5.0s (to first token + majority of stream) | ≤ 5.0s |
| Citation resolution | ≤ 0.5s | ≤ 0.5s |
| Diagram generation (only if triggered; treated as a non-blocking SSE event emitted after `done` is otherwise ready) | excluded from p95 (async, best-effort) | excluded from p95 |
| **Total (excluding diagram)** | **≤ 8.5s** (0.5s headroom to the 10s target) | **≤ 12.5s** (2.5s headroom to the 15s target) |

Per-stage budgets are enforced with per-call timeouts (CODING_STANDARDS.md §5) and are the basis for alerting thresholds in `DEVOPS.md` §Monitoring Architecture — a stage consistently exceeding its budget pages the owning team before the aggregate SLO is breached.

## 20. Disaster Recovery & High Availability

- Multi-AZ deployment for all stateful stores (PostgreSQL, Redis, Qdrant).
- Circuit breakers and provider failover in the Multi-LLM Gateway prevent a single external outage from causing a platform outage.
- Health/readiness probes remove unhealthy pods from load-balancer rotation automatically.
- Full backup/DR mechanics (RPO/RTO per store, restore runbook ownership) are consolidated in the next section rather than split across documents.

## 20a. Backup Strategy & Disaster Recovery (Consolidated)

| Store | Backup Mechanism | RPO | RTO | Notes |
|-------|--------------------|-----|-----|-------|
| PostgreSQL | Continuous WAL archiving + nightly base backup | ≤ 15 min | ≤ 1 hour | DATABASE.md §19-20 for schema-level detail |
| Qdrant | Periodic snapshot export per collection to object storage | ≤ 1 hour | ≤ 2 hours | Recovery replays ingestion events since snapshot (idempotent) |
| Redis | AOF persistence + periodic RDB snapshot | Best-effort (cache/session data is reconstructible; only Streams/DLQ backlogs are not) | ≤ 30 min | Session/short-term memory loss is tolerable (degrades to "forgot recent turns," not data corruption); queue backlogs are backed by consumer-group offsets, not solely in-memory state |
| Object Storage | Native versioning + cross-region replication | Near-zero (synchronous regional replication) | ≤ 30 min (failover to replica region) | Lifecycle policy per DATABASE.md §21 |

- Cross-region backup replication for the production tier across all four stores.
- A documented, quarterly-tested restore runbook covers: full-region failover, single-store corruption recovery, and point-in-time recovery for a specific tenant's data (supports both disaster recovery and GDPR/FERPA-driven "restore then selectively erase" scenarios).
- Incident severity tiers and on-call escalation are defined in `SECURITY.md` §13; this section is the systems-level counterpart (what gets restored and how fast), not the incident-response process itself.

## 21. Object Storage Architecture

- **Bucket layout:** `uploads/{tenant_id|"shared"}/{user_id}/{yyyy}/{mm}/{object_id}` for raw student uploads; `diagrams/{answer_id}/{diagram_id}.svg` for generated diagrams; `documents/{tenant_id|"shared"}/{document_id}/v{version}/` for ingested knowledge-base source files.
- **Access:** no bucket or prefix is publicly listable; all client access is via short-lived signed URLs (SECURITY.md §6). Diagrams are the one asset class fronted by a CDN (see §CDN) since they are read repeatedly and are non-sensitive once generated (they don't reveal the underlying student's raw image).
- **Lifecycle:** raw uploads transition to a cheaper storage tier after 30 days and are deleted at 90 days (DATABASE.md §21); diagrams and document source files are retained per the document retention policy (they're citation-relevant, unlike a raw phone photo).

## 22. CDN

- Generated diagrams and any other cacheable static assets are served through a CDN in front of Object Storage, using content-addressed object keys (the diagram's storage key is derived from its content hash) so cache invalidation is never required — a changed diagram simply gets a new key.
- Raw student uploads are **never** put behind the CDN (they're read once by the OCR pipeline, are sensitive, and gain nothing from edge caching).
- The CDN is a pure performance optimization for BG-1 (latency) and a cost optimization (offloads repeat-view traffic from Object Storage egress); it is not on the critical path for the answer-generation SLO (§Performance Budget), since diagram delivery is asynchronous relative to the core answer.

## 23. Cloud Deployment

```mermaid
flowchart TB
    subgraph K8s Cluster
        ING[Ingress Controller - SSE-aware, buffering disabled]
        subgraph ns-core
            APIPODS[API Pods]
            WORKERPODS[Worker Pods]
            SCHEDPODS[Scheduler / CronJobs]
        end
        subgraph ns-data
            PGOP[PostgreSQL - managed or operator]
            REDISOP[Redis - managed or operator]
            QDRANTOP[Qdrant Cluster]
        end
        HPA[Horizontal Pod Autoscalers + KEDA Scalers]
    end
    ING --> APIPODS
    APIPODS --> PGOP
    APIPODS --> REDISOP
    APIPODS --> QDRANTOP
    WORKERPODS --> PGOP
    WORKERPODS --> QDRANTOP
    SCHEDPODS -.enqueues.-> WORKERPODS
    HPA -.scales.-> APIPODS
    HPA -.scales.-> WORKERPODS
```

- Cloud-agnostic core: no proprietary managed-service API called directly from the domain layer; managed services (e.g., managed Postgres) are acceptable as infrastructure adapters behind the same port interfaces used for self-hosted equivalents.
- Full Helm chart layout, GitHub Actions pipeline definition, and autoscaling/monitoring configuration are documented in `DEVOPS.md` rather than duplicated here.

## 24. Technology Decisions

| Decision | Problem | Solution | Benefits | Trade-offs | Alternatives |
|----------|---------|----------|----------|------------|--------------|
| FastAPI + Pydantic v2 | Need async-first, typed, fast API framework | FastAPI for routing/validation, Pydantic for DTOs | Async-native, auto OpenAPI docs, strong typing, native SSE support (`StreamingResponse`) | Python GIL limits raw CPU-bound throughput per process | Django REST (heavier, sync-first), Flask (less async-native) |
| PostgreSQL | Need a strongly consistent system of record | PostgreSQL 16 with async SQLAlchemy 2.0 | ACID, mature tooling, JSONB for flexible fields | Vertical limits without sharding | MySQL (weaker JSON/window function ergonomics), NoSQL (weaker consistency for auth/billing data) |
| Redis | Need low-latency cache/session/queue substrate | Redis 7 (cache, session store, Streams) | Simplicity, wide ecosystem, sub-ms latency | In-memory cost at scale | Memcached (no persistence/streams), Kafka (heavier for this scale initially) |
| Qdrant | Need a vector store with metadata filtering | Qdrant as primary vector DB | Native filtering, good recall/latency, self-hostable | Newer ecosystem vs. pgvector | pgvector (simpler ops, weaker at scale), Pinecone/Weaviate (vendor lock-in / cost) |
| LangGraph | Need a controllable multi-step RAG/agent orchestration | LangGraph graphs for RAG and memory pipelines | Explicit state machine, easier to test/observe than free-form agents | Additional framework to learn/maintain | Hand-rolled orchestration (more flexible, more boilerplate) |
| Multi-LLM Gateway (custom) | Avoid vendor lock-in (BG-4) | Provider-agnostic interface with routing policy | Failover, cost optimization, capability routing | Extra abstraction layer to maintain | Direct SDK calls per provider (simpler, but locks routing logic into call sites) |
| SSE over WebSockets | Need low-latency answer streaming without bidirectional requirements | Server-Sent Events on top of FastAPI `StreamingResponse` | Simpler infra (plain HTTP), easier WAF/proxy compatibility, sufficient for one-directional token streaming | No native bidirectional channel (acceptable — no current requirement needs one) | WebSockets (justified only if real-time collaborative doubt-solving, SRS.md §13, is scheduled) |
| Kubernetes | Need portable, scalable orchestration | K8s + Helm across environments | Portability, mature autoscaling/rollout primitives | Operational complexity | Serverless (less control over long-running workers/GPU pools) |
| KEDA (for queue-depth scaling) | HPA custom metrics are imprecise for queue-depth-driven worker scaling | KEDA scalers reading Redis Streams/RabbitMQ queue depth directly | Precise, fast-reacting autoscaling for OCR/ingestion worker pools | One more cluster add-on to operate | Pure HPA custom-metrics (less precise, higher latency to scale) |
