# app/modules/retrieval

Enterprise Hybrid Retrieval Engine (Milestone 7) — retrieves the most relevant knowledge for a future answer-generation milestone. No LLM generation, no citations, no conversation memory — retrieval only. Follows `CODING_STANDARDS.md` §3's `api/application/domain/infrastructure` layout, with one structural difference from every prior module: this is a **synchronous, query-time** module, not a background-job pipeline — there is no `QueuePort`/worker wiring here at all.

| Path | Responsibility |
|---|---|
| `domain/` | `SearchQuery`/`RetrievalLog` entities (plain append-only audit records, no state machine — a search either happened or it didn't), `RetrievalFilters` value object, the exception hierarchy, `ReRankerPort`, and every repository port. |
| `application/pipeline.py` | `HybridRetrievalPipeline` — the single shared embed→dense→sparse→fuse→re-rank→threshold→persist implementation both `SearchUseCase` and `RetrieveContextUseCase` run identically, so search behavior and logging never drift between the two endpoints. |
| `application/use_cases/` | `SearchUseCase`, `RetrieveContextUseCase` (thin response-shaping wrappers over the pipeline), `DebugRetrievalUseCase`, `SearchStatisticsUseCase`. |
| `infrastructure/` | `qdrant_search_client.py` (dense search + metadata filter builder), `fusion.py` (Reciprocal Rank Fusion), `rerankers/` (`LexicalOverlapReRanker` — real, always-available floor; `CrossEncoderReRanker` — real, optional, lazily-imported), `context_builder.py` (dedup, parent-child merge, token-budget compression), `retrieval_cache.py` (Redis), ORM models, repositories, unit of work. |
| `api/` | `router.py` (`/retrieval/...` routes — all synchronous `200`s, no `202`/polling shape), `schemas.py`, `dependencies.py`. |

## Scope decisions made during implementation

- **Sparse search is real PostgreSQL full-text search, not a dedicated BM25 engine.** `ts_rank_cd`/`plainto_tsquery` against a GIN index on `chunks.content` (`chunking`'s table, extended this milestone — see below) — a real, production-viable keyword-relevance method without introducing Elasticsearch/Tantivy as new infrastructure.
- **`LexicalOverlapReRanker` is the always-available floor**, real token-overlap (Jaccard) scoring — the same role `HashingEmbeddingProvider` plays for embeddings. `CrossEncoderReRanker` (`sentence-transformers`, optional, lazily-imported) is real and correct but unreachable in this sandbox (no model download), the identical situation every optional ML adapter in this codebase is in.
- **No query expansion (HyDE).** Explicitly out of scope — HyDE requires an LLM call to generate a hypothetical answer, and this milestone's spec explicitly excludes LLM calls entirely.
- **Context compression is truncation-based, not summarization-based.** Duplicate removal + parent-child merge + greedy token-budget truncation — no LLM call, consistent with "No LLM generation yet."
- **Two narrow, justified extensions to `app.modules.chunking`** were required and added this milestone: `SearchChunksByKeywordUseCase` (the sparse-search leg, backed by a new `search_by_keywords` repository method and the new GIN index) and `GetChunksByIdsUseCase` (content hydration — Qdrant payloads never carry full chunk text, so dense-search results need a separate fetch). Both are published application-layer use cases, the same cross-module reuse pattern chunking itself established against OCR — retrieval never touches chunking's ORM/repositories directly.
- **One narrow extension to `app.modules.embedding`**: `EmbedQueryUseCase`, embedding a single free-text query using the currently-active `EmbeddingVersion`.
- **Retrieval caching operates on the ranked candidate list, not the final formatted response.** A cache hit skips embed/dense/sparse/fusion/re-rank entirely; content hydration and context assembly (which differ between `/search` and `/context`) still run on every call — cheap Postgres lookups compared to the actual search work, and this avoids needing to reconstruct two different response dataclass shapes from a single cached JSON blob.
- **"Load Tests"** (explicitly requested) are real concurrent-request and cache-latency assertions within `pytest` against a real HTTP API/Postgres/Qdrant — not a dedicated k6/Locust harness, a documented scope boundary rather than a silent substitution.

## A real design correction made during implementation

`EMBEDDING_PAYLOAD_VERSION` was bumped from 1 to 2 (`app.modules.embedding.domain.constants`) — `grade`/`language`/`version`/`parent_chunk_id` were added to every Qdrant point's payload once retrieval (a real consumer) needed them for metadata filters and parent-child context-assembly merge. Extended exactly when needed, not speculatively during Milestone 6.
