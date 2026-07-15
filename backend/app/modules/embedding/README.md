# app/modules/embedding

Embedding Generation & Vector Database Indexing (Milestone 6) — converts an already-chunked processing job's chunks into vector embeddings and indexes them in Qdrant with full metadata synchronization, following `CODING_STANDARDS.md` §3's `api/application/domain/infrastructure` layout.

| Path | Responsibility |
|---|---|
| `domain/` | `EmbeddingVersion`/`EmbeddingJob`/`Embedding` entities, `EmbeddingProvider`/`AuditAction` enums (`EmbeddingJob.status` reuses the foundation `ProcessingStatus` enum, same as OCR/chunking), the exception hierarchy, and every repository port plus `EmbeddingProviderPort`. |
| `application/use_cases/` | `SubmitEmbeddingJobUseCase`, `GetEmbeddingJobUseCase`, `ListEmbeddingJobsUseCase`, `CancelEmbeddingJobUseCase`, `RetryEmbeddingJobUseCase`, `ReindexUseCase`, `DeleteEmbeddingsUseCase`, `CollectionStatsUseCase` (API-triggered, request/response), and `ProcessEmbeddingJobUseCase` (worker-triggered pipeline orchestrator; not a `UseCase[Req, Resp]`, mirroring `ProcessOCRJobUseCase`/`ProcessChunkingJobUseCase`). |
| `application/services.py` | `get_or_create_active_version` — lazily bootstraps the default `EmbeddingVersion` from `Settings.embedding_default_*` the first time any job is submitted against a fresh deployment. |
| `infrastructure/providers/` | `hashing.py` (`HashingEmbeddingProvider` — the always-available floor), `openai_adapter.py`, `gemini_adapter.py`, `sentence_transformers_adapter.py`, `ollama_adapter.py` (real, optional, lazily-imported named-provider adapters), `provider_factory.py` (resolves the right adapter for an `EmbeddingVersion`). |
| `infrastructure/` (root) | `qdrant_collection_manager.py` (collection create/upsert/delete/alias-swap/snapshot/stats), `payload_builder.py`, `vector_quality.py` (checksum + quality gate), `embedding_cache.py` (Redis), `task_names.py`, `task_handlers.py`, ORM models, repositories, unit of work. |
| `api/` | `router.py` (`/embeddings/...` routes), `schemas.py`, `dependencies.py`. |

## Scope decisions made during implementation

- **`HashingEmbeddingProvider` is the default provider, not a fallback.** Real feature-hashing (the "hashing trick"), deterministic and dependency-free — plays the role Tesseract plays for OCR: the floor every deployment has, regardless of which API keys/local models are configured. Unlike OCR's "zero engines available" scenario, this means the embedding pipeline is **genuinely exercised end-to-end** in this sandbox (real vectors, real Qdrant collections/points), not just a degraded no-op path.
- **Four named providers ship as real, correct, optional adapters** (`openai`/`google-generativeai`/`sentence-transformers` via the `embedding-providers` Poetry group; `ollama` needs no extra dependency, just `httpx`) — none reachable in this sandbox (no API keys, no local model, no Ollama server), the identical situation OCR's PaddleOCR/EasyOCR/Tesseract adapters were in.
- **No Model Registry integration.** `embedding_versions` is module-local, not an `AI_PLATFORM.md` Model Registry entry — see `RAG_DESIGN.md` §0a for the full rationale. It follows the same single-active-row invariant `PromptVersion` already established.
- **Duplicate detection operates at two levels**: intra-batch (chunks with identical `content_hash` within one provider call are deduped before the call) and cross-job (`embeddings.content_hash` + `embedding_version_id` lookup, reusing a vector already stored in Qdrant via a `retrieve()` call rather than a second provider call).
- **Qdrant payload never carries chunk text.** Postgres (`chunks.content`, owned by `app.modules.chunking`) remains the text source of truth — the payload stays small and query-relevant.
- **No query-time retrieval.** Per the milestone's explicit "Do NOT: Retrieve, Generate Answers, Call LLM" — this module only generates and indexes; a later RAG milestone queries the collections this module maintains.

## A documented defensive design decision

`QdrantCollectionManager.swap_active_alias` fetches the existing aliases first and only includes a `DeleteAliasOperation` for `chunks_active` when that alias actually already exists, rather than unconditionally issuing delete-then-create — the first-ever activation has no prior alias to delete, and an unconditional delete risked failing against a real Qdrant server on that first call. Verified against a real Qdrant container end-to-end (`test_real_chunks_are_embedded_and_upserted_into_a_real_qdrant_collection`), including the first-activation path, not just asserted in isolation.
