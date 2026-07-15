# app/modules/workflow

LangGraph AI Workflow Orchestration Engine (Milestone 8) — orchestrates every prior AI module (classification, retrieval, re-ranking, context compression, model routing) into one 13-node pipeline, without calling an LLM provider or generating a final answer. Follows `CODING_STANDARDS.md` §3's `api/application/domain/infrastructure` layout.

| Path | Responsibility |
|---|---|
| `domain/` | `WorkflowExecution`/`WorkflowExecutionStep` entities (the same job-shaped state-machine pattern `OCRJob`/`ProcessingJob`/`EmbeddingJob` established, plus `checkpoint()`/`resume()`), `WorkflowState` (`TypedDict(total=False)` — LangGraph's native, most efficient state shape, converted to real dataclasses only at the application-layer boundary), `NodeName`/`NODE_ORDER`/`WORKFLOW_VERSION`, exception hierarchy, repository ports. |
| `infrastructure/nodes/` | The 13 raw node functions — pure `WorkflowState -> dict` transforms, zero retry/timeout logic inline. |
| `infrastructure/node_factory.py` | Wraps a raw node with bounded exponential-backoff retry, an `asyncio.wait_for` timeout, and a circuit-breaker check, *before* the node is registered with the graph — the only place retry/timeout logic exists in this module. |
| `infrastructure/circuit_breaker.py` | A lightweight, in-process, per-node-name `CircuitBreaker` — a genuine new abstraction, the first cross-cutting per-unit resilience wrapper in this codebase. |
| `infrastructure/graph_builder.py` | `WorkflowGraphBuilder` — constructs the compiled `StateGraph[WorkflowState]`, wires the canonical linear edges plus the `hybrid_retrieval`-failure conditional edge to `final_formatter`. |
| `infrastructure/node_registry.py` | Maps `NodeName -> raw node function`, given per-request `NodeDependencies` (the two cross-module use-case calls the graph needs). |
| `infrastructure/text_heuristics.py` | Local, deterministic (no-LLM) tokenizer/keyword-extraction/subject-classification/intent-classification helpers backing `question_classification`/`query_expansion`/`diagram_decision`. |
| `application/use_cases/` | `ExecuteWorkflowUseCase` (drives the compiled graph via `astream(..., stream_mode="updates")`, persists a checkpoint + trace step after every node), `GetWorkflowExecutionUseCase`, `ListWorkflowExecutionsUseCase`, `CancelWorkflowExecutionUseCase`, `ResumeWorkflowExecutionUseCase` (composes `ExecuteWorkflowUseCase.run()` seeded from the last `state_snapshot`), `GetExecutionTraceUseCase`. |
| `api/` | `router.py` (`/workflow/executions...` routes), `schemas.py`, `dependencies.py`. |

## The 13 nodes and what each one honestly does without an LLM

| Node | Real work performed |
|---|---|
| `question_received` | Validates/normalizes the entry state. |
| `question_classification` | Deterministic keyword-match subject/intent tagging (`text_heuristics.classify_subject`/`classify_intent`) — no LLM call. |
| `query_expansion` | Appends the question's own significant keywords back onto itself — a real, cheap recall-boosting technique, not LLM-based paraphrase expansion. |
| `metadata_filtering` | Turns `question_classification`'s output into a `SearchFiltersRequest`-shaped filter dict. |
| `hybrid_retrieval` | The one and only call into Milestone 7's `RetrieveContextUseCase` — real dense+sparse+RRF+re-rank+compress. |
| `re_ranking` | A **workflow-level** confidence gate on retrieval's already-internally-reranked result — not a re-query. |
| `context_compression` | Workflow-specific token re-budgeting (reserving room for conversation history + system instructions retrieval has no notion of). |
| `prompt_builder` | Assembles a sectioned prompt object (`system`/`context`/`history`/`question` kept separate — `SECURITY.md` §5's prompt-injection-surface reduction) — never invoked this milestone. |
| `llm_router` | *Selects* a model version via `ai_platform.ResolveActiveModelForCapabilityUseCase` — never invokes it. |
| `response_validation` | Real grounding-check logic; takes its genuine "nothing to validate, `llm_response is None`" branch every run this milestone (forward-compatible, not a stub). |
| `citation_assembly` | Deterministic structural extraction of retrieved-chunk metadata into a citation-shaped list — no claim-to-source resolution (no claim exists yet). |
| `diagram_decision` | Deterministic keyword-trigger heuristic producing a diagram *request* — no diagram generation. |
| `final_formatter` | Deterministic terminal summary (`status`/`confidence`/counts) — the graph's only always-reached node. |

## Scope decisions made during implementation

- **No retrieval-retry loop.** `RAG_DESIGN.md` §5's original `GRADE ⇄ REWRITE` loop was not ported as-is: re-running `hybrid_retrieval` against an unchanged query would return an unchanged confidence score every time, since this milestone's `query_expansion` has no LLM to rewrite the query differently on a second pass — an infinite-loop risk for zero benefit. Replaced with a one-shot workflow-level confidence gate; documented as a correction in `RAG_DESIGN.md` §0c.
- **Own-repository-layer Checkpoint/Trace, not LangGraph's native `BaseCheckpointSaver`.** Avoids a second psycopg-based DB client alongside the existing SQLAlchemy engine; durability comes from the same `WorkflowUnitOfWork`/repository layer every other module uses.
- **`ModelVersion` multi-active tie-break policy, defined here since nothing else specifies one**: cheapest `cost_per_1k_tokens` wins, ties broken by earliest `promoted_at`.
- **In-process, not Redis-backed, circuit breaker** — a deliberate scope choice; cross-instance breaker-state sharing is a real future upgrade behind the same interface.
- **Resume Support is an idempotent replay, not a true partial-graph resume**: `ResumeWorkflowExecutionUseCase` re-runs the whole compiled graph seeded from the last persisted `state_snapshot` rather than resuming mid-graph — safe because every node this milestone is a pure, side-effect-free (beyond the one retrieval read) function of its input state.
