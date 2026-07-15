# Conversation Memory System Design
## Study Matrix — AI Doubt Solving Assistant

Version: 1.2.0 · Status: Milestone 11 — Conversation Memory implemented as a deliberately-simplified two-tier subset of this document's five-tier taxonomy

---

## 0a. Milestone 11 Implementation Status

`app.modules.memory` implements §4/§5/§6/§11 as a **two-tier** model — `MemoryType.SHORT_TERM_TURN` (verbatim recent turns) and `MemoryType.LONG_TERM_SUMMARY` (one compressed rolling summary per conversation) — both persisted as flat `memory_items` rows (§2's reserved schema, implemented for the first time this milestone), not the full five-tier taxonomy §2 designs. Corrections/refinements against the original text:

| Original claim | What actually shipped | Why |
|---|---|---|
| §3/§4: Redis `session:{user_id}:{conversation_id}` as the durable short-term store, a separate tier from "Short-Term Memory" (Postgres-adjacent working context) | One tier, not two: short-term turns are persisted directly to `memory_items` (Postgres), with Redis (`memory:{conversation_id}`) used only as a cache of the *assembled* context — a read-through cache in front of Postgres, not itself the source of truth for session state. | A separate Redis-only "Session Memory" tier with its own sliding-TTL persistence would duplicate `memory_items`' own `expires_at`-based lifecycle for no behavioral gain at this milestone's scale; the cache still delivers the same "avoid re-assembling context every turn" latency win §12 asks for. |
| §5: summarization triggered inline via "a low-latency small-model call" | Compression (`domain/compression.py`) is real, deterministic, and dependency-free — concatenative, truncated-from-the-oldest-end folding of aging turns, the same "always-available floor" role `HashingEmbeddingProvider`/`LexicalOverlapReRanker` play elsewhere — not an LLM call. | No unbudgeted inline LLM latency is introduced by a purely internal bookkeeping operation; a real LLM-summarization upgrade behind the same `compress_turns`/`merge_summaries` seam is a documented, honest future extension, not required for this milestone's correctness. |
| §6: async extraction worker classifying durable facts (grade level, preferences, weak topics) into `memory_items` | **Not implemented.** Every `memory_items` row this milestone is a turn or a turn-summary — no separate fact-extraction pipeline, no personalization-fact classification. | Genuinely out of this milestone's scope (`Do NOT: Student APIs, Admin APIs, Analytics, Monitoring, Deployment` plus the milestone brief's named feature list: "short/long-term, summary, compression, expiration, Redis cache, vector memory refs" — extraction-worker personalization was never named). Flagged here rather than silently substituted with the summary tier alone. |
| §6/§7: `memory_semantic` Qdrant collection, semantic search by embedding similarity + `importance_score` | **Not implemented.** `MemoryItem.vector_ref` exists (nullable, always `None` this milestone) as the reserved column for a future embedding write, but no `memory_semantic` collection is created and no semantic memory search runs. | The milestone brief's own "vector memory refs" phrasing is honored literally — a *reference field* is reserved — without building the full embedding-write-plus-search pipeline, which has no consumer yet (no query-time memory-fusion call site exists until a future Question Orchestration milestone). |
| §7: three-way fusion (session + summary + semantic search) | Two-way: recent short-term turns + the rolling summary, assembled by `GetConversationContextUseCase` into one `ConversationContext` (`recent_turns`, `summary`, `estimated_tokens`). No semantic-search leg, per the row above. | Same scope boundary — nothing to fuse from a tier that doesn't exist yet. |
| §11: expiration & cleanup | Implemented: every `memory_items` row gets an `expires_at` (`Settings.memory_item_ttl_days`, default 90) at write time; `ExpireStaleMemoryUseCase` is a real, callable maintenance sweep — **not** wired to an automatic scheduler, since this codebase has no Background Scheduler yet (`ARCHITECTURE.md` §13a remains a forward design), the same documented gap every prior TTL-based cleanup in this codebase already carries. | Confirmed as designed, modulo the scheduler wiring, which was never this module's own gap to begin with. |

**Not implemented this milestone** (flagged, not silently substituted): Knowledge Memory (§2's row — owned by `RAG_DESIGN.md`, unaffected), personalization fact-extraction (§9), GDPR-facing deletion/export endpoints (§10 — no Student/Admin API exists yet for any module this milestone). `docs/ROADMAP.md`'s Question Orchestration milestone is the natural place to add semantic memory search and fact extraction once there's a real query-time caller to fuse them into a prompt.

## 0. Changelog (v1.0.0 → v1.1.0)

| Fix | Change |
|-----|--------|
| Redis key inconsistency | `session:{user_id}:{conversation_id}` (this document's original key) is now the canonical form platform-wide — DATABASE.md §10 was corrected to match this document, not the other way around, since only this form supports concurrent conversations. |
| Embedding version tracking | `memory_items.embedding_model_version` now exists (DATABASE.md §0/§2) alongside `embedding_ref`. |
| Unbudgeted inline summarization latency | §5 now cross-references its explicit latency allocation in ARCHITECTURE.md §19 (Performance Budget). |

## 1. Scope

Give the assistant continuity — within a single conversation and across a student's history — without exceeding LLM context budgets or violating privacy/retention requirements (SRS.md FR-7/FR-8, SECURITY.md §12 GDPR).

## 2. Memory Taxonomy

| Type | Lifespan | Store | Example |
|------|----------|-------|---------|
| Session Memory | Duration of an active conversation (sliding TTL) | Redis | The last 10 turns of the current chat |
| Short-Term Memory | Minutes to hours; working context for the active task | Redis | "User is currently working through a 5-part calculus problem" |
| Long-Term Memory | Persistent until expired/deleted by user or policy | PostgreSQL + Qdrant (`memory_semantic`) | "User is in Grade 10, prefers step-by-step explanations" |
| Knowledge Memory | Persistent, shared (not per-user) | Qdrant `kb_chunks_v{n}` | Curriculum content (owned by RAG_DESIGN.md, referenced here for contrast) |
| Semantic Memory | Persistent, per-user, embedding-indexed | Qdrant `memory_semantic` | Durable facts retrievable by meaning, not just recency |
| Conversation Summary | Persistent, compressed | PostgreSQL | Rolling summary replacing raw turns beyond a window |

## 3. Architecture

```mermaid
flowchart TB
    TURN[New Conversation Turn] --> SESS[Redis: Session Memory - sliding window]
    SESS -->|window exceeded| SUMM[Summarization Node]
    SUMM --> PGSUM[Postgres: Conversation Summary]
    TURN --> EXTRACT[Async Extraction Worker]
    EXTRACT -->|durable fact detected| MEMWRITE[Write Memory Item]
    MEMWRITE --> PG[Postgres: memory_items row]
    MEMWRITE --> VDB2[Qdrant: memory_semantic embedding]
    QUERYTIME[Query-Time Retrieval] --> SESSREAD[Read: Session Memory]
    QUERYTIME --> SUMMREAD[Read: Conversation Summary]
    QUERYTIME --> SEMSEARCH[Semantic Search: memory_semantic filtered by user_id]
    SESSREAD --> FUSION[Memory Fusion]
    SUMMREAD --> FUSION
    SEMSEARCH --> FUSION
    FUSION --> PROMPT[Assembled Prompt Context]
```

## 4. Short-Term / Session Memory

- Every turn (question + answer pair) is appended to a Redis list keyed `session:{user_id}:{conversation_id}` with a sliding TTL (default 24h idle expiry, DATABASE.md §10).
- A fixed window (e.g., last 10 turns) is read verbatim into the prompt; older turns roll off into the **Conversation Summary** rather than being dropped outright, so context degrades gracefully instead of hard-cutting.

## 5. Conversation Summarization & Compression

- When the session window exceeds its limit, a summarization step condenses the oldest turns into an updated rolling summary (stored in PostgreSQL against the `conversations` row), replacing raw turns in the prompt with a compact narrative — preserving the "what problem are we solving and where did we get to" context at a fraction of the token cost.
- Summarization is triggered inline (synchronous, low-latency small-model call) rather than deferred to async, since it directly affects the next turn's prompt quality. This call has its own explicit latency allocation — ≤ 0.5s, folded into the "Session/memory fetch" line of ARCHITECTURE.md §19's Performance Budget — rather than being an unaccounted-for addition to the p95 target, closing the gap flagged in the readiness review.

## 6. Long-Term Memory Extraction

- An **async extraction worker** (queue-driven, ARCHITECTURE.md §13) reviews completed turns for durable, cross-session-worthy facts: stated grade level, subject preference, recurring weak topics, explicitly stated preferences ("explain with diagrams", "I prefer shorter answers").
- Extraction uses a constrained classification prompt (extract-or-abstain) rather than free-form generation, minimizing false-positive memory writes.
- Each accepted fact becomes a `memory_items` row (DATABASE.md §2) with an `importance_score`, an `embedding_model_version` (DATABASE.md §14), and is embedded into `memory_semantic` for retrieval by meaning, not just by user ID. The embedding model used is the same registered entry resolved via `AI_PLATFORM.md` §1 as the RAG pipeline uses (RAG_DESIGN.md §3) — a single Model Registry promotion upgrades both knowledge and memory embeddings consistently.

## 7. Retrieval-Time Memory Fusion

- At query time, three sources are fused into the prompt's memory section: the verbatim session window (§4), the rolling conversation summary (§5), and a semantic search over `memory_semantic` filtered to the current `user_id` and ranked by a combination of similarity and `importance_score` (RAG_DESIGN.md §4 hybrid-ranking pattern applied to memory rather than knowledge chunks).
- Token budget for the memory section is fixed (RAG_DESIGN.md §7); if fused candidates exceed budget, lowest `importance_score`/similarity items are dropped first.

## 8. Storage Summary

| Store | Responsibility |
|-------|-----------------|
| Redis | Session window (verbatim recent turns), sliding TTL |
| PostgreSQL | Conversation summaries, `memory_items` relational record, expiration bookkeeping |
| Qdrant (`memory_semantic`) | Embedding index over `memory_items` for meaning-based retrieval, strictly filtered by `user_id` |
| LangGraph Memory | The LangGraph checkpointer persists in-flight graph state (RAG_DESIGN.md §5) for the duration of a single request/response cycle — distinct from the durable memory described here, and never retained beyond that cycle |

## 9. Personalization

- `memory_items` tagged `memory_type = preference` directly influence prompt construction (e.g., answer verbosity, diagram-first explanations) without requiring the user to restate preferences each session, satisfying FR-8.

## 10. Privacy

- `memory_semantic` queries are always filtered by `user_id` — cross-user retrieval is structurally impossible, not merely policy-enforced (DATABASE.md §11).
- Memory extraction explicitly excludes sensitive categories not relevant to tutoring (no extraction of health, financial, or other special-category data even if incidentally mentioned) — the extraction prompt is scoped to academic-context facts only.
- User-facing Memory API (API_SPEC.md §8) allows viewing and deleting individual memory items or erasing all long-term memory, satisfying GDPR erasure (SECURITY.md §12).

## 11. Memory Expiration & Cleanup

- Every `memory_items` row carries an `expires_at`; default expiry (e.g., 12 months of inactivity) unless reinforced by continued relevance (a scheduled sweep job extends or expires items based on recent retrieval hits, DATABASE.md §10).
- A scheduled cleanup worker purges expired items from both PostgreSQL and their corresponding Qdrant vectors atomically (best-effort two-phase delete with a reconciliation sweep to catch orphaned vectors).

## 12. Performance Optimization & Scalability

- Session memory reads/writes are O(1) Redis list operations on the hot path — no PostgreSQL round-trip required to serve the next turn's session context.
- Long-term extraction and cleanup are fully asynchronous, off the request-critical path (ARCHITECTURE.md §13).
- `memory_semantic` searches are small per-query (filtered to one user's items, typically low hundreds at most) keeping p95 retrieval latency negligible relative to the knowledge-base search in RAG_DESIGN.md.
