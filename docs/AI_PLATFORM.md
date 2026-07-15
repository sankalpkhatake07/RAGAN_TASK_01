# AI Platform: Registries, Evaluation, Cost, and Safety
## Study Matrix — AI Doubt Solving Assistant

Version: 1.3.1 · Status: Milestone 11 — Prompt Registry (§2) gains one narrow published read extension for `app.modules.answer_generation`; no other change since Milestone 10. Hallucination/Safety Validation (§6) is now partially addressed by `answer_generation`'s own deterministic guardrails (see `RAG_DESIGN.md` §0d) — a real ML classifier remains design-only here.

---

## 0f. Milestone 11 Implementation Status

`app.modules.ai_platform` gained one new published application-layer use case, `ResolveActivePromptForTemplateKeyUseCase` (`application/use_cases/resolve_active_prompt_use_case.py`) — resolves the `active` `PromptVersion` for a known template `key`, published for `app.modules.answer_generation` to fetch its grounding/QA prompt at generation time. The same "narrow, additive, published extension through the module's existing seam" pattern `ResolveActiveModelForCapabilityUseCase` (Milestone 8) and `ListActiveModelVersionsForCapabilityUseCase` (Milestone 9) already established — no internals reopened, no schema change. Returns `None` (not an error) when the template exists but has no active version yet, distinct from `PromptTemplateNotFoundError` when the key itself is unregistered — a real, actionable configuration gap rather than a silently-substituted hardcoded fallback prompt (`CLAUDE.md`'s "never hardcode prompts").

## 0e. Milestone 10 Implementation Status

`app.modules.ai_platform` extends §2 (Prompt Registry) in place — a deliberate continuity decision, not a new module, since §2 already designates `ai_platform` as the Prompt Registry's owner and "architecture is frozen" governs cross-module boundaries, not deepening an already-owning module's internals. Corrections/refinements against the original §2 text:

| Original claim | What actually shipped | Why |
|---|---|---|
| §2: "`prompt_id`, `version`, `template_body`, `required_variables`, `target_model_capability_tags`" | `required_variables: frozenset[str]` replaced with a proper child entity, `PromptVariable` (`name`, `is_required`, `default_value`, `description`), persisted in a new `prompt_variables` table — the sole source of truth for a version's variable contract. `target_model_capability_tags` shipped as designed (`PromptTemplate.target_capability_tags`). A new `category: PromptCategory` field (9 values: question_answering, ocr_cleanup, classification, retrieval, summarization, citation, diagram, memory, evaluation) was added, matching the milestone's named Prompt Types — not present in the original §2 text. | A flat frozenset couldn't carry per-variable defaults or descriptions needed for the Preview API's "render with supplied or default values" behavior; a child entity was the smallest change that supported it. |
| §2: "loaded at runtime via a `PromptRegistry` port... never inline string-built" | Confirmed as designed. The renderer (`infrastructure/rendering/template_renderer.py`) uses Jinja2 (`jinja2.Environment(autoescape=False)` — prompts are not HTML, autoescaping would corrupt them) for `validate_syntax`, `referenced_variable_names` (via `jinja2.meta.find_undeclared_variables`), `validate_variables_declared`, and `render`. Template syntax and variable-declaration validation now run at version-registration time (`RegisterPromptVersionUseCase`), rejecting malformed templates and undeclared `{{ variables }}` before they can ever be persisted. | Not a deviation — this is the "Template Validation" and "Renderer" requirements the milestone brief named explicitly, layered onto the existing port. |
| §2: "Prompt changes go through the same `shadow → canary → active` rollout as models" | Confirmed, with one addition not in the original text: promotion to `active` now requires an **Approval Workflow** gate — `PromptVersion.approval_status` (`pending`/`approved`/`rejected`) must be `approved` before `promote(ACTIVE)` succeeds (`409 PROMPT_VERSION_NOT_APPROVED` otherwise). Gated by a new permission, `ai_platform:prompts:approve`, granted to `content_admin` (its first-ever non-empty permission grant) and inherited by `platform_admin`. | The milestone brief explicitly named "Approval Status" and "Approval Workflow" as required; a prompt reaching production traffic without a second set of eyes is exactly the kind of silent-quality-regression risk §2's own rationale (`"a prompt change can shift answer quality as materially as a model change"`) already warns about. |
| Not in original §2 | **Rollback**: `PromptVersion.rollback_activate()` — a deliberate, narrow bypass of the normal forward-only `shadow→canary→{active,deprecated}` transition graph, scoped only to `PromptVersion` (not `ModelVersion`), reactivating a `deprecated` version directly and deprecating whichever version is currently active in the same operation. **Diff**: `infrastructure/prompt_diff.py`, a `difflib.unified_diff` wrapper comparing two versions' bodies. **Preview**: renders a version against caller-supplied or default variable values without persisting anything, surfacing `missing_required`/`warnings`/`estimated_tokens`. **Audit**: a new `PromptAuditEntry` aggregate (table `prompt_audit`) — a structured, prompt-specific history distinct from the platform-wide `audit_logs` table, queryable per-template via `GET /admin/prompts/{template_id}/history`. | All four were named explicitly in the milestone brief's feature list (Rollback, Diff, Preview, Analytics/Audit) and had no prior design text to compare against — implemented as net-new, additive capabilities on top of the existing versioning/rollout model. |

**Table-naming note** (continuity decision, not a spec deviation): the milestone brief's own text refers to `prompts`/`prompt_versions` tables; this implementation keeps the already-shipped Milestone 3 names `prompt_templates`/`prompt_versions` rather than renaming shipped tables to match literal spec wording, and adds `prompt_variables`/`prompt_audit` as the two genuinely new tables.

**Not implemented this milestone** (flagged, not silently substituted): Prompt Analytics/Metrics as a dedicated `/analytics` surface (the milestone brief listed "Metrics, Analytics" alongside Preview/Cache — this document's §7 already routes prompt-linked analytics through `/analytics/quality`, and no new prompt-specific analytics endpoint was added); Prompt Cache (a runtime rendered-prompt cache, distinct from `llm_gateway`'s response cache — not required for the CRUD/versioning/approval surface this milestone specified, and no consumer yet reads rendered prompts at request-serving time to benefit from one).

## 0d. Milestone 9 Implementation Status

`app.modules.llm_gateway` (Enterprise Multi-LLM Gateway) implements §4 (Cost Tracking) and §5 (Token Accounting) as designed, plus the routing behavior §1 already anticipated: "The Multi-LLM Gateway's routing policy reads from the Model Registry rather than a hardcoded provider list." Corrections/refinements against the original text:

| Original claim | What actually shipped | Why |
|---|---|---|
| §4: "`cost_usd` computed from the Model Registry's `cost_per_1k_tokens` and the actual token counts" | Implemented exactly as designed — `GenerateCompletionUseCase._record` computes `(total_tokens / 1000) * ResolvedModel.cost_per_1k_tokens`, using the same field `ResolveActiveModelForCapabilityUseCase` (Milestone 8) already reads. | Confirmed correct as originally designed; no change needed. |
| §5: "populated from the provider's own usage response where available, or computed via the model's tokenizer as a fallback" | Four of five adapters (OpenAI, Anthropic, Gemini, Azure OpenAI) read real usage from the provider SDK response; Ollama falls back to a character-count estimator (`CHARACTERS_PER_TOKEN_ESTIMATE`, the same heuristic `retrieval`/`chunking` already use) when `prompt_eval_count`/`eval_count` are absent — never a real tokenizer (no tokenizer dependency was added this milestone), but never a null token count either. | A real per-provider tokenizer for every SDK is a heavier dependency footprint than this milestone's scope justified; the character-based estimator is the same honest, provider-agnostic fallback already established elsewhere in this codebase. |
| §1: "routing policy reads from the Model Registry" | `ProviderRouter` reads via a new published `ai_platform` use case, `ListActiveModelVersionsForCapabilityUseCase` — a ranked-list sibling of Milestone 8's `ResolveActiveModelForCapabilityUseCase` (which collapses to one winner via a fixed cheapest-first tie-break); the Gateway needs the full ranked list to apply its own selectable strategy (cost/latency/priority/manual/capability). | `ResolveActiveModelForCapabilityUseCase`'s single-winner shape wasn't reusable for a router that needs a *fallback chain*, not just one candidate — a narrow, additive extension through the module's existing published seam, not a redesign of it. |

**Not implemented this milestone** (flagged, not silently substituted): pre-call token-budget enforcement (§5's second half — "a request is never sent to the provider already over budget" — remains `RAG_DESIGN.md` §7's concern, the `prompt_builder` workflow node, unchanged); Evaluation Framework (§3) gating on promotion; Hallucination/Safety Validation (§6). No live provider was reachable in this sandbox (no API keys, no local Ollama server) — every adapter is real, correct SDK-mapping code verified via unit tests at the `LLMProviderPort` boundary with fakes, the same "real adapter, no live network in this sandbox" situation OCR's engines and embedding's named providers were already in.

## 0c. Milestone 3 Implementation Status

`app.modules.ai_platform` implements §1 (Model Registry: `AIModel`/`ModelVersion`) and §2 (Prompt Registry: `PromptTemplate`/`PromptVersion`) exactly as designed here — versioned catalog entries with a `shadow → canary → active → deprecated` rollout lifecycle, admin CRUD/promotion under `/admin/models` and `/admin/prompts` (`API_SPEC.md` §11), and an audit trail for every mutation.

One implementation-time refinement to §1/§2's rollout model, not present in the original design: **model versions and prompt versions enforce different "how many active at once" invariants.** `ModelVersion` permits multiple simultaneously-`active` entries — routing/failover across several active providers (the Multi-LLM Gateway, `docs/ROADMAP.md` M7) needs more than one live candidate. `PromptVersion` permits **at most one** `active` version per template — prompt resolution must be deterministic, so promoting a second version to `active` while one is already active is rejected (`409 PROMPT_VERSION_ALREADY_ACTIVE`) until the existing one is explicitly deprecated. This distinction was not called out in the original §1/§2 text and is documented here as the canonical behavior going forward.

Everything else in this document — Evaluation Framework (§3), Cost Tracking (§4), Token Accounting (§5), Hallucination Metrics & Safety Validation (§6) — remains a forward design; no code implements it yet. §7's Integration Points table is still the correct forward-looking reference for which future pipeline stage will read from these registries.

## 0. Why This Document Exists

The readiness review found that Model Registry, Prompt Registry, Evaluation Framework, Cost Tracking, Token Accounting, Hallucination Metrics, and Safety Validation were each *referenced* by ARCHITECTURE.md/RAG_DESIGN.md/SECURITY.md but never *owned* by any single document — meaning the SRS's own performance targets (recall@10 ≥ 92%, OCR accuracy targets, SRS.md §9) had no defined measurement pipeline. This document is the single owner of all seven concerns. Every other document references this one rather than re-describing any of them.

## 1. Model Registry

- A versioned catalog of every model the platform can invoke: LLM providers/models (for generation), embedding models (for RAG/memory), the re-ranker (cross-encoder), the OCR engines (OCR_DESIGN.md §12), the diagram-worthiness classifier (ARCHITECTURE.md §12), and the content-safety classifier (§6 below).
- Each entry carries: `model_id`, `provider`, `version`, `capability_tags` (e.g., `math`, `long-context`), `cost_per_1k_tokens`, `status` (`shadow` / `canary` / `active` / `deprecated`), and a link to its latest Evaluation Framework run (§3).
- The Multi-LLM Gateway's routing policy (ARCHITECTURE.md §20) reads from the Model Registry rather than a hardcoded provider list — adding a new provider/model is a registry entry plus an adapter (ARCHITECTURE.md §5), not a routing-logic change.
- Rollout follows the registry's `status` field: new entries start `shadow` (receive traffic copies but responses aren't shown to users, used to gather eval data), promote to `canary` (a small, feature-flag-gated percentage of real traffic, ARCHITECTURE.md §14), then `active`. A `deprecated` model remains invocable for reproducing historical answers but is excluded from new routing decisions.

## 2. Prompt Registry

- Every prompt template (system instructions, RAG grounding template, citation-extraction template, summarization template, diagram-detection template, safety-classification template) is a versioned artifact: `prompt_id`, `version`, `template_body`, `required_variables`, `target_model_capability_tags`.
- Templates are loaded at runtime via a `PromptRegistry` port (RAG_DESIGN.md §7, CODING_STANDARDS.md §26) — never inline string-built in application code.
- The resolved `(prompt_id, version)` pair is recorded on every `llm_requests` row (DATABASE.md §2) alongside the model used, so any historical answer's exact prompt+model combination is reproducible for debugging or a later evaluation re-run.
- Prompt changes go through the same `shadow → canary → active` rollout as models (§1), gated by Feature Flags (ARCHITECTURE.md §14), because a prompt change can shift answer quality as materially as a model change.

## 3. Evaluation Framework

Closes the gap where SRS.md §9 sets hard targets (RAG recall@10 ≥ 92%, OCR printed-text accuracy ≥ 98%, OCR handwriting accuracy ≥ 90%) with no defined measurement mechanism.

- **Golden datasets**: curated, versioned evaluation sets per subsystem — a labeled OCR set (ground-truth transcriptions across printed/handwriting/equation/table categories), a labeled retrieval set (query → known-relevant chunk IDs, for recall@k), and a labeled answer-quality set (question → reference answer + required citations, for grounding/citation-correctness scoring). Stored in Object Storage (ARCHITECTURE.md §21) under `eval-datasets/{subsystem}/v{n}/`, versioned independently of application code.
- **Evaluation runs**: triggered (a) automatically on every candidate model/prompt promotion from `shadow` to `canary` (§1/§2), and (b) on a schedule (weekly regression run against `active` models, owned by the Background Scheduler, ARCHITECTURE.md §13a) to catch silent drift (e.g., an upstream LLM provider changing model behavior without a version bump on their side).
- **Execution**: runs on the dedicated `eval-workers` pool (ARCHITECTURE.md §13), never on request-serving capacity; results are written to an `eval_runs` table (subsystem, dataset_version, model/prompt version under test, metric name, metric value, pass/fail against the SRS threshold, timestamp).
- **Gating**: a candidate model/prompt cannot be promoted from `canary` to `active` if its evaluation run fails any SRS.md §9 threshold; this is an automated CI-style gate (`DEVOPS.md` §GitHub Actions Workflow references this check for any PR that changes a prompt template or default model config), not a manual judgment call.
- **Reporting**: aggregated eval trends are surfaced on the Analytics API (`/analytics/quality`, API_SPEC.md §12) alongside live production feedback-ratio signals, so offline eval and online quality can be compared side by side.

## 4. Cost Tracking

- Every LLM invocation (generation, summarization, diagram-detection, safety-classification, embedding) writes an `llm_requests` row (DATABASE.md §2) with `cost_usd` computed from the Model Registry's `cost_per_1k_tokens` (§1) and the actual token counts (§5).
- Per-tenant and per-user cost rollups are materialized on the same schedule as other analytics aggregates (DATABASE.md §17) and exposed via `/analytics/cost` (API_SPEC.md §12), broken down by provider, model, and request type (answer generation vs. internal pipeline calls like summarization/classification) — the internal-calls breakdown matters because those are easy to undercount if only "answers" are tracked.
- Cost-aware routing (ARCHITECTURE.md §20 rationale for the Multi-LLM Gateway) reads live cost data to prefer the cheapest model meeting the requested capability/latency tier (BG-4/NFR "Cost Efficiency," SRS.md §6), re-evaluated on the same cadence as provider health checks (DATABASE.md §10, `provider:health:{provider}`).

## 5. Token Accounting

- `llm_requests.prompt_tokens` / `completion_tokens` / `total_tokens` (DATABASE.md §2) are populated from the provider's own usage response where available, or computed via the model's tokenizer as a fallback (some providers under-report on streaming responses) — a request is never left with a null token count, since cost tracking (§4) and context-budget enforcement (RAG_DESIGN.md §7) both depend on it.
- Token budgets per prompt section (RAG_DESIGN.md §7: context/memory/instructions split) are enforced *before* the call using the same tokenizer, so a request is never sent to the provider already over budget and rejected — token accounting is predictive (pre-call budget check) as well as retrospective (post-call cost/analytics record).

## 6. Hallucination Metrics & Safety Validation

Two distinct guardrail concerns, kept separate because they answer different questions and can fail independently:

- **Hallucination Metrics** (the "is this grounded in evidence" question): the `VERIFY` node in RAG_DESIGN.md §5/§8 produces a per-answer grounding score (fraction of claims traced to a `chunk_id`/`cited_answer_id` vs. flagged as ungrounded, DATABASE.md §15). These scores are aggregated into the Evaluation Framework's answer-quality metric (§3) and are also spot-sampled in production (a small percentage of live answers re-scored asynchronously post-response) to catch drift between offline eval and real traffic.
- **Safety Validation** (the "is this appropriate to show this audience" question, SECURITY.md §5c): a distinct content-safety classifier screens generated answers and user-submitted free text before persistence/display. Implementation: a lightweight classifier model (registered in the Model Registry, §1) scores for self-harm, explicit content, and harassment categories; any category above threshold routes to a human-review queue (`/admin/safety-queue`, tracked as an Admin API addition) rather than being shown to the student, and the triggering interaction is retained (not silently dropped) for review and for tuning the classifier threshold over time.
- Both metrics are recorded per-answer (`answers` table gains no new columns — they're stored in `eval_runs`/a lightweight `answer_quality_signals` append-only table keyed by `answer_id`, to avoid bloating the hot-path `answers` row with analytics-only fields) and surfaced together on `/analytics/quality` (API_SPEC.md §12) so a regression in either is visible without cross-referencing two different tools.

## 7. Integration Points (Cross-Reference Index)

| Pipeline Stage (ARCHITECTURE.md §8) | Governed By |
|---|---|
| OCR engine selection | Model Registry (§1) |
| RAG retrieval / embedding | Model Registry (embedding model version, §1) + DATABASE.md `embedding_model_version` columns |
| Context assembly | Prompt Registry (§2) token budget rules |
| LLM Generation | Model Registry (routing) + Prompt Registry (template) + Token Accounting (§5, pre-call budget) |
| Safety Validation (post-generation) | Safety Validation (§6) |
| Guardrails / grounding check | Hallucination Metrics (§6) |
| Diagram-worthiness detection | Model Registry (classifier entry, §1) |
| Post-response analytics | Cost Tracking (§4) + Hallucination/Safety metrics (§6), both surfaced via `/analytics/quality` and `/analytics/cost` |

This table is the canonical answer to "which document defines the behavior of pipeline stage X" for every AI-platform-level concern — other documents link here rather than redefining these mechanics locally.
