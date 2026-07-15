# Retrieval-Augmented Generation (RAG) Design
## Study Matrix — AI Doubt Solving Assistant

Version: 1.5.0 · Status: Milestone 11 — Answer Generation, Citation resolution, and Guardrails (§5's `GENERATE`/citation-resolution slice, §6, §8) implemented as a standalone, published capability (`app.modules.answer_generation`/`app.modules.citation`) — **not yet wired into `workflow`'s LangGraph graph** (§5's `REGEN` retry loop and SSE streaming, §9, remain design-only) · Orchestration: LangGraph

---

## 0d. Implementation Status (Milestone 11)

`app.modules.answer_generation` (composing `app.modules.citation` and `app.modules.memory`) implements the real generation/citation/guardrail capability §5's `GENERATE`/`VERIFY`/`CITE3` nodes and §6/§8 describe — but as a **standalone, directly-callable use case** (`GenerateAnswerUseCase`), not as new nodes inside `workflow`'s compiled graph. Corrections against the original text:

| Original claim | What actually shipped | Why |
|---|---|---|
| §5: `GENERATE`/`VERIFY`/`REGEN` as `workflow` graph nodes, with `REGEN` bounded-retrying on a failed `VERIFY` | `GenerateAnswerUseCase` runs generation → citation/grounding scoring → guardrails as one straight-line sequence, not inside `workflow` at all. No `REGEN` retry loop — a guardrail failure (`answer_below_grounding_threshold`, PII, toxicity) is reported on the response (`guardrail_passed: bool`, `guardrail_flags: list[str]`) for the caller to act on, not automatically retried. | `workflow` (Milestone 8) is frozen by design, specifically so a later milestone could build the real generation capability without reopening the graph — wiring `llm_router`/`response_validation`/`citation_assembly`/`final_formatter` to actually call this new capability is Question Orchestration's job (still not-yet-implemented; this milestone's own brief excludes Student/Admin APIs). A bounded regeneration retry loop is a real, meaningful future upgrade behind the same `GenerateAnswerUseCase` seam, deferred rather than built against a graph integration that doesn't exist yet. |
| §6: `CITE3` resolves referenced `chunk_id`s to citation records written to a `citations` table | `app.modules.citation` is a pure domain/application services module with **no table of its own** — `Citation` value objects are computed (`extract_citations`, `referenced_citations`, `score_grounding`) and embedded on the `answers.citations` JSON column, owned by `answer_generation`. `page_number` is reserved on `Citation` but always `None` — no page-level provenance is tracked anywhere upstream (OCR/chunking never persisted one). | A citation has no independent lifecycle apart from the answer it's attached to (the same DDD aggregate-boundary judgment `FlagAssignment`/`PromptVariable` already established) — a dedicated table would be premature normalization with no second consumer yet. |
| §8: Hallucination Prevention & Guardrails, plus `AI_PLATFORM.md` §6's Safety Validation classifier | `answer_generation.domain.guardrails` implements real, deterministic checks: lexical-overlap grounding score (`citation.domain.grounding`, the same Jaccard-similarity floor `retrieval.LexicalOverlapReRanker` already uses), prompt-injection pattern detection, PII regex detection (email/phone/SSN), and a small keyword-based toxicity check — never a second LLM call. | A real ML content-safety classifier (`AI_PLATFORM.md` §6) is a documented, honest future upgrade; this floor exists so a real guardrail check runs today, the same "always-available floor" role `HashingEmbeddingProvider`/`LexicalOverlapReRanker` play elsewhere in this codebase. |
| §9: Streaming Responses via SSE | **Not implemented.** `GenerateAnswerUseCase` returns one complete response; no SSE/streaming path exists for this new capability (`llm_gateway.StreamCompletionUseCase` exists from Milestone 9 but isn't called here). | Out of this milestone's named feature list (`Response Formatter: Markdown, JSON, Streaming` was named, but no HTTP surface exists yet to stream *to* — the same "no Student API this milestone" boundary). Wiring `StreamCompletionUseCase` into a future streaming-capable `GenerateAnswerUseCase` variant is a real, additive future extension. |

**Not implemented this milestone** (flagged, not silently substituted): `REGEN` retry loop, SSE streaming, a `citations` database table, a real ML safety classifier, semantic memory fusion into the prompt (see `MEMORY_ENGINE.md` §0a) — `answer_generation.GenerateAnswerRequest.memory_summary`/`memory_recent_turns` accept memory context as plain input fields, but no call site wires `memory.GetConversationContextUseCase`'s output into a real generation request yet, since that requires a real conversation-facing caller that doesn't exist until Question Orchestration ships.

## 0c. Implementation Status (Milestone 8)

`app/modules/workflow` implements §5's control-flow shape — a `StateGraph` of discrete, independently testable nodes with explicit state transitions — but as a **13-node linear pipeline with one conditional fallback edge**, not §5's original `RETRIEVE ⇄ REWRITE`/`GENERATE ⇄ REGEN` bounded-retry-loop shape. Corrections against the original §5 text:

| §5 claim | What actually shipped | Why |
|---|---|---|
| `RETRIEVE → RERANK2 → GRADE {sufficient/insufficient} → REWRITE → RETRIEVE` loop | A linear `hybrid_retrieval → re_ranking → context_compression` sequence with **no retry loop back to retrieval** — `re_ranking` applies a workflow-level confidence gate (`WORKFLOW_CONFIDENCE_GATE`) on top of retrieval's own already-applied threshold; below it, the execution is marked `retrieval_degraded` and flows straight through to `final_formatter`, never re-querying. | `RetrieveContextUseCase` (Milestone 7) already runs embed→dense→sparse→fusion→re-rank→threshold→dedupe→merge→compress as one atomic, internally-optimized call; a second, LLM-free "should we retry" signal has nothing but the same confidence score to act on, so looping back would just re-run identical retrieval and get an identical score — an infinite-loop risk without a real different query, since `query_expansion` (this milestone's LLM-free node) has already run once, upstream, and re-running it wouldn't produce different keywords. `REWRITE`'s real value (an LLM-driven, context-aware query rewrite) is unavailable this milestone since `Do NOT: Call OpenAI/Claude/Gemini` — a future milestone that adds real query rewriting can reintroduce this loop against `hybrid_retrieval` directly. |
| `GENERATE → VERIFY {passes/fails} → REGEN → VERIFY` loop | Not implemented. `llm_router` *selects* a model version (AI Platform's Model Registry) but never invokes it; `response_validation` runs real grounding-check logic but takes its genuine "nothing to validate, `llm_response is None`" branch every run this milestone, since no generation call is ever made. | Explicitly out of scope: `Do NOT: Call OpenAI/Claude/Gemini, Generate Final Answers`. `response_validation`'s grounding-overlap logic is real, forward-compatible code — it will exercise its other branch the moment a future milestone populates `llm_response` — not a stub that needs rewriting later. |
| `CITE3: resolves referenced chunk_ids to citation records ... written to the citations table` | `citation_assembly` is a deterministic structural extraction from `context_blocks` (chunk IDs, chapter, section, score) into the `WorkflowState`'s `citations` field — no `citations` table write, no LLM-driven claim-to-chunk-ID resolution (there's no generated claim yet to resolve against). | Citation *resolution against generated claims* requires a generated answer, which doesn't exist this milestone. This node is the honest, real subset of §6 achievable without one: making retrieved-source metadata available in a citation-shaped form for whichever future milestone adds real claim-to-source resolution. |
| Node Factory / retry / circuit breaker | Not named in §5 at all — added this milestone as `infrastructure/node_factory.py` + `infrastructure/circuit_breaker.py`, wrapping every node with bounded retry (exponential backoff), a timeout, and a per-node-name in-process circuit breaker before graph registration. | §5's original design assumed nodes either "pass" or route via an explicit domain-level branch (`GRADE`, `VERIFY`); it never addressed a node's own *infrastructure* failing (a DB timeout, Qdrant unreachable) — Milestone 8's explicit `Error Handling: Retry, Fallback, Timeout, Cancellation, Circuit Breaker` requirement needed a real answer, added as a cross-cutting wrapper rather than duplicated per-node. |
| Checkpoint/Resume/Execution Trace | Not named in §5 at all — added via `WorkflowExecution`/`WorkflowExecutionStep` entities and their repositories, persisted after every completed node. | Milestone 8's explicit `Checkpoint Support`/`Resume Support`/`Execution Trace` requirements. A deliberate choice to persist through the same repository/UoW layer every other module uses, rather than LangGraph's native `BaseCheckpointSaver` protocol (which would need a second, psycopg-based DB client). |

`workflow_executions`/`workflow_execution_steps` (Checkpoint + Execution Trace — not originally named in this document, added by the milestone spec) persist every run for `GET /workflow/executions/{id}`, `GET /workflow/executions/{id}/trace`, and `POST /workflow/executions/{id}/resume` (see the backend `README.md`'s Milestone 8 section for the full endpoint list).

## 0b. Implementation Status (Milestone 7)

`app/modules/retrieval` implements the retrieval slice of §4 below — hybrid dense+sparse search, RRF fusion, re-ranking, and context assembly — explicitly **not** query expansion (HyDE), generation, LangGraph orchestration (§5), or citation tracking (§6), all still design-only. Corrections against the original §4 text:

| §4 claim | What actually shipped | Why |
|---|---|---|
| "Sparse Search: BM25" | Real PostgreSQL full-text search (`ts_rank_cd`/`plainto_tsquery` against a GIN index on `chunks.content`), not a dedicated BM25 engine (Elasticsearch/Tantivy). | No new search infrastructure was introduced for this milestone; Postgres full-text search is a real, production-viable keyword-relevance method without adding an external dependency. A true BM25 engine remains a possible later upgrade behind the same sparse-search call site. |
| "Query Expansion... HyDE-style" | Not implemented — the query embedded and searched is exactly the caller's `query_text`. | Explicitly out of scope per this milestone's spec ("No LLM generation yet" — HyDE requires an LLM call to generate the hypothetical answer). |
| "Re-ranking: cross-encoder" | Real, optional `CrossEncoderReRanker` (`sentence-transformers`, lazily-imported, disabled by default) plus a real, dependency-free, always-available `LexicalOverlapReRanker` floor — the same "always-available floor + optional heavy adapter" pattern `HashingEmbeddingProvider`/OCR's engine chain established. | No cross-encoder model is available in this sandbox; the floor re-ranker keeps the pipeline genuinely, deterministically testable end-to-end regardless. |
| "Results are cached (`cache:rerank:{query_hash}`...10 min TTL)" | Implemented as `retrieval:ranking:{cache_key}` (the fused+re-ranked+thresholded chunk-ID/score list, not just the re-rank step alone) plus a separate `retrieval:qvec:{...}` query-vector cache, both `Settings.retrieval_cache_ttl_seconds`-configurable (default 600s). | Caching the whole ranked-candidate result (not only the re-rank sub-step) skips embed+dense+sparse+fusion+re-rank entirely on a cache hit, a larger latency win than caching re-ranking alone. |
| "Context Compression: selected passages are trimmed/summarized" | Real duplicate removal (by `content_hash`) + parent-child merge (chunks sharing a `parent_chunk_id` concatenated in `sequence_number` order) + greedy token-budget truncation (`Settings.retrieval_context_token_budget`) — no LLM-based summarization. | Summarization requires a generation call, out of scope per this milestone's "No LLM generation yet" boundary; truncation-based compression is the real, LLM-free equivalent. |

`search_queries`/`retrieval_logs` (§4's logging — not originally named in this document, added by the milestone spec) persist every search for the new `GET /retrieval/debug/{id}` and `GET /retrieval/stats` endpoints (`API_SPEC.md` §3c).

## 0a. Implementation Status (Milestone 6)

`app/modules/embedding` implements the embedding-generation and Qdrant-indexing slice of §3 below — **not** the full ingestion pipeline (§2) or any of query-time retrieval (§4), LangGraph orchestration (§5), citation tracking (§6), or the rest of this document, all of which remain design-only pending later milestones. Specific corrections against the original §3 text, made when it met a real implementation:

| §3 claim | What actually shipped | Why |
|---|---|---|
| "The embedding model in use is a registered entry in `AI_PLATFORM.md` §1 (Model Registry)" | A module-local `embedding_versions` table (`provider`/`model_name`/`dimension`/`is_active`), not an `AI_PLATFORM.md` Model Registry entry. | The Model Registry (Milestone 3) models *generation* LLM providers; retrofitting it to also govern embedding models was out of this milestone's scope. `embedding_versions` follows the identical "one active row, single-active invariant" pattern `PromptVersion` established, so a future consolidation is a data-migration, not a redesign. |
| Collection named `kb_chunks_v{n}` | Collection named `chunks_v{embedding_version_id}` (`QDRANT_COLLECTION_PREFIX`), aliased as `chunks_active`. | `kb_` implied a "Knowledge Base" document-level versioning scheme (§10) that doesn't exist yet; naming instead keys directly off `embedding_versions.id`, the actual unit of cutover this milestone manages. |
| Payload includes "subject, grade level, `tenant_id`, document version, `embedding_model_version`" | Payload includes `chunk_id`/`processing_job_id`/`ocr_job_id`/`tenant_id`/`content_hash`/`sequence_number`/`document_sequence`/`chunk_type`/`subject`/`chapter`/`section`/`topic`/`page_start`/`page_end`, versioned via `payload_version` (`EMBEDDING_PAYLOAD_VERSION`). `grade`/`language`/`version`/`parent_chunk_id` were added in Milestone 7 (payload v2) once retrieval's metadata filters and parent-child context assembly needed them; document-level "document version" still doesn't exist (traces to the Knowledge Base `documents` table, which isn't built yet). | Payload only carries fields real inputs (OCR + chunking output) actually produce, extended exactly when a real consumer (retrieval) needed the field, not speculatively. |
| "Incremental Updates... a scheduled Embedding Refresh job" | Implemented as an on-demand `POST /embeddings/reindex` endpoint (design explanation §4), not a scheduler-triggered job — `docs/ROADMAP.md`'s scheduler infrastructure doesn't exist yet. | Re-indexing is user/ops-triggered for now; a scheduled trigger is a thin wrapper around the same use case whenever a scheduler exists. |
| "cutting over via alias swap (zero-downtime)" | Implemented exactly as described — `QdrantCollectionManager.swap_active_alias` atomically re-points `chunks_active`. | Confirmed correct as originally designed; no change needed. |

Everything else in §3 (real Qdrant storage, incremental upsert without full rebuild) is implemented as designed. §2's chunking step is implemented by a separate, already-shipped module (`app.modules.chunking`, Milestone 5) rather than as a stage inside this pipeline — this document's flowchart predates that module boundary decision.

## 0. Changelog (v1.0.0 → v1.1.0)

| Fix | Change |
|-----|--------|
| Tenant filtering was ungrounded | `tenant_id` in Qdrant payloads (§3) now traces to the real `documents.tenant_id` column (DATABASE.md §0/§2), not an assumed field. |
| Model/prompt/eval ownership unclear | §3/§5/§7 now explicitly defer to `AI_PLATFORM.md` for Model Registry, Prompt Registry, and Evaluation Framework rather than describing them ad hoc. |
| Unbounded `REGEN` retry | §5 now states the same explicit bound already applied to `GRADE`/retrieval retries. |
| Re-ranker fallback undefined | §4 now defines behavior when the re-ranker is unavailable. |

## 1. Scope

Ground every answer in retrievable, citable source material (textbooks, notes, prior curated answers) rather than relying solely on LLM parametric knowledge, per BG-2/FR-3/FR-5 (SRS.md).

## 2. Ingestion Pipeline

```mermaid
flowchart LR
    SRC[Source Doc: PDF/DOCX/Image] --> PARSE[Parse: text + layout]
    PARSE -->|scanned pages| OCR2[OCR Subsystem]
    PARSE --> META[Metadata Extraction: subject/grade/title]
    OCR2 --> CHUNK[Chunking]
    META --> CHUNK
    CHUNK --> EMB[Embedding Generation]
    EMB --> STORE[Qdrant Upsert + Postgres chunk row]
    STORE --> VERSION[Version + Alias Management]
```

- **PDF Parsing**: layout-aware extraction (text blocks, headings, tables) preserving reading order; scanned/image-only pages route through the OCR subsystem (OCR_DESIGN.md) before chunking.
- **Metadata Extraction**: subject, grade level, source title, and licensing/ownership tag attached at ingestion time (see SRS.md §8 assumptions on content licensing) and stored per DATABASE.md `documents`/`chunks`.
- **Chunking**: semantic/recursive chunking (target ~300-500 tokens, overlap ~15%) that respects section boundaries (never splits mid-equation or mid-table); tables and equations are chunked as atomic units with their own metadata tag.
- **Document Versioning**: re-ingesting an updated source creates a new `documents.version`; the previous version's chunks remain queryable for citation resolution on historical answers but are excluded from new retrieval (DATABASE.md §6).

## 3. Embedding & Vector Storage

- Embeddings generated via a configured embedding-model port (`EmbeddingProviderPort`), swappable independent of the LLM generation provider. The embedding model in use is a registered entry in `AI_PLATFORM.md` §1 (Model Registry) — the pipeline resolves "which embedding model" from the registry, not a hardcoded config value, so a version upgrade is a registry promotion (`shadow → canary → active`), not a code change.
- Stored in Qdrant (`kb_chunks_v{n}` collection, DATABASE.md §11) with payload metadata enabling pre-filtered search (subject, grade level, `tenant_id`, document version, `embedding_model_version`). `tenant_id` is sourced directly from `documents.tenant_id` (DATABASE.md §0/§2) — every chunk inherits its parent document's `tenant_id` at ingestion time, closing the gap where this field was previously referenced without a grounding source.
- **Incremental Updates**: new/changed documents are embedded and upserted without a full collection rebuild; a scheduled **Embedding Refresh** job re-embeds content when the embedding model itself is upgraded, writing to a new collection version and cutting over via alias swap (zero-downtime).

## 4. Query-Time Retrieval

```mermaid
flowchart LR
    Q[Query: OCR text + user text + memory context] --> EXP[Query Expansion]
    EXP --> DENSE[Dense Search: Qdrant kNN]
    EXP --> SPARSE[Sparse Search: BM25]
    DENSE --> FUSE[Reciprocal Rank Fusion]
    SPARSE --> FUSE
    FUSE --> RERANK[Cross-Encoder Re-rank]
    RERANK --> COMPRESS[Context Compression]
    COMPRESS --> CTXOUT[Final Context + Source Refs]
```

- **Hybrid Search**: dense vector search (semantic recall) combined with BM25 sparse search (exact-term/keyword precision, important for formula symbols, named theorems, proper nouns) fused via Reciprocal Rank Fusion rather than a naive score average.
- **Metadata Filters**: subject/grade/tenant filters applied at the vector-store query level (pre-filtering, not post-filtering) to keep latency predictable as the corpus grows (DATABASE.md §18).
- **Query Expansion**: the user's raw doubt is expanded with synonyms/related terms (and, where useful, an LLM-generated hypothetical answer — HyDE-style) to improve recall before the search step.
- **Re-ranking**: top-K fused candidates (e.g., top 50) are re-scored by a cross-encoder re-ranker and truncated to the top-N (e.g., 5-8) that actually enter the prompt context, trading retrieval recall for generation precision. Results are cached (`cache:rerank:{query_hash}`, DATABASE.md §10, 10 min TTL) since repeat/similar curriculum queries are common. **Re-ranker fallback**: if the re-ranker service is unavailable (timeout/circuit-breaker open, CODING_STANDARDS.md §5), the pipeline falls back to the fused RRF ordering from the hybrid-search step directly, truncated to the same top-N — degraded precision, not a failed request.
- **Context Compression**: selected passages are trimmed/summarized to fit the target model's context budget while preserving the spans needed for citation attribution (never compress away the citable source pointer).

## 5. LangGraph Orchestration

```mermaid
flowchart TB
    START([Start]) --> RETRIEVE[Node: Retrieve]
    RETRIEVE --> RERANK2[Node: Rerank]
    RERANK2 --> GRADE{Node: Grade relevance}
    GRADE -->|sufficient| COMPRESS2[Node: Compress Context]
    GRADE -->|insufficient| REWRITE[Node: Rewrite Query]
    REWRITE --> RETRIEVE
    COMPRESS2 --> GENERATE[Node: Generate Answer]
    GENERATE --> VERIFY[Node: Verify Grounding / Hallucination Check]
    VERIFY -->|fails| REGEN[Node: Regenerate with stricter grounding prompt]
    REGEN --> VERIFY
    VERIFY -->|passes| CITE3[Node: Attach Citations]
    CITE3 --> END([End])
```

- Each node is a discrete, independently testable unit with explicit state transitions — chosen over a free-form agent loop specifically so retrieval quality and hallucination checks are inspectable and gate-able steps (ARCHITECTURE.md §24 rationale).
- The `GRADE` node allows at most a bounded number of retrieval retries (e.g., 2) before falling back to an explicit "insufficient source material" disclosure in the answer rather than looping indefinitely.
- The `REGEN` node is bounded identically: at most 2 regeneration attempts with a progressively stricter grounding instruction; if the `VERIFY` node still fails after the bound, the graph terminates into the same explicit "insufficient source material" disclosure path as an exhausted `GRADE` loop, rather than looping indefinitely or silently returning an ungrounded answer.

## 6. Citation Tracking

- Every chunk that survives into the final compressed context is tagged with its `chunk_id`; the `GENERATE` node's prompt requires the model to reference which supplied context IDs support each claim.
- The `CITE3` node resolves referenced `chunk_id`s to citation records (source title, locator, relevance score) written to the `citations` table (DATABASE.md §2), guaranteeing FR-5's "every factual claim has a resolvable citation" requirement — claims with no supporting `chunk_id` are explicitly labeled as model-generated without a source rather than silently uncited.

## 7. Prompt Engineering & Token Optimization

- Prompts are versioned templates owned by the **Prompt Registry** (`AI_PLATFORM.md` §2), loaded via a `PromptRegistry` port (never inline string-built in business logic, per CODING_STANDARDS.md); each template clearly delimits system instructions, retrieved context (labeled per-source), conversation memory, and the user's question as distinct, unambiguous sections to reduce prompt-injection surface (SECURITY.md §5).
- Token budget is allocated explicitly per section (e.g., 60% context, 20% memory, 20% instructions/question) and enforced by the compression step (§4) rather than left to truncate unpredictably at the model's hard limit; token counts are measured and recorded per `AI_PLATFORM.md` §5 (Token Accounting), predictively before the call (budget enforcement) and retrospectively after it (cost/analytics).

## 8. Hallucination Prevention & Guardrails

- Mandatory grounding: the `VERIFY` node checks that generated claims map back to supplied context or are explicitly flagged as ungrounded, per FR-5. The resulting grounding score is a Hallucination Metric owned by `AI_PLATFORM.md` §6, aggregated into both offline evaluation (`AI_PLATFORM.md` §3) and live production sampling.
- A separate Safety Validation guardrail (SECURITY.md §5c, `AI_PLATFORM.md` §6) screens for unsafe/age-inappropriate content — a distinct check from grounding, since an answer can be perfectly grounded yet still fail a safety check (or vice versa). Both must pass before a response is released to the client; a grounding failure routes to `REGEN` (§5), while a safety failure routes to the human-review queue (`AI_PLATFORM.md` §6) rather than being retried automatically.

## 9. Streaming Responses

- Generation is streamed token-by-token to the client via SSE (`GET /questions/{id}/stream`, API_SPEC.md §4a) once the `GENERATE` node begins, with citations and diagram references attached as final structured SSE events after `CITE3` completes — balancing perceived latency (BG-1) against the need to post-process citations after generation. This is the canonical streaming mechanism referenced by ARCHITECTURE.md §7a; polling (`GET /questions/{id}`) is the documented fallback for clients that cannot hold an SSE connection.

## 10. Document Versioning & Knowledge Base Administration

- Content admins manage ingestion/versioning/retirement through the Knowledge API (API_SPEC.md §5); retired documents remain resolvable for historical citations but are excluded from new retrieval (DATABASE.md §6).
- A staging ingestion mode allows a content admin to preview retrieval quality against a not-yet-published document version before promoting it live.

## 11. Performance Optimization

- Pre-filtered hybrid search keeps p95 retrieval latency bounded regardless of corpus growth (DATABASE.md §18); re-ranking is applied only to the fused top-K, not the full candidate set, to control cross-encoder cost.
- Hot chunks cached in Redis (DATABASE.md §16) reduce repeat-query latency for common curriculum topics.
- Embedding refresh and large re-ingestion jobs run on the async worker pool (ARCHITECTURE.md §13), never blocking the query-time path.
