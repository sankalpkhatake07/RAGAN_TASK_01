# Enterprise Coding Standards
## Study Matrix — AI Doubt Solving Assistant

Version: 1.1.0 · Status: Milestone 0 — Architecture Corrections Applied · Language: Python 3.12

---

## 0. Changelog (v1.0.0 → v1.1.0)

| Fix | Change |
|-----|--------|
| Feature flag convention missing | §4a added. |
| CI tool unnamed | §23 now points to `DEVOPS.md` §1 for the concrete GitHub Actions workflow rather than describing stages in the abstract only. |
| Tenant-scoping easy to omit | §14 now requires `tenant_id` as a mandatory (not optional) repository method parameter for tenant-scoped aggregates. |

## 1. Python Style Guide

- PEP 8 as the baseline, enforced by automated formatting (`ruff format` or `black`) — no manual style debates in review.
- Line length 100 chars (matches `ruff`/`black` default-adjacent convention for readable diffs on wide type hints).
- No wildcard imports; no mutable default arguments; no bare `except:`.

## 2. Naming Conventions

| Element | Convention | Example |
|---------|------------|---------|
| Modules/packages | `snake_case` | `question_orchestration/` |
| Classes | `PascalCase` | `AnswerGenerationService` |
| Functions/variables | `snake_case` | `resolve_citations()` |
| Constants | `UPPER_SNAKE_CASE` | `MAX_UPLOAD_SIZE_MB` |
| Interfaces/Ports | `PascalCase` + `Port` suffix | `LLMProviderPort` |
| Adapters/Implementations | `PascalCase` + provider/tech name | `OpenAIProviderAdapter`, `QdrantVectorStoreAdapter` |
| Pydantic DTOs | `PascalCase` + `Request`/`Response`/`DTO` suffix | `QuestionCreateRequest` |
| SQLAlchemy models | `PascalCase`, singular | `class Question(Base)` |
| Test files | `test_<module_under_test>.py` | `test_answer_generation_service.py` |

## 3. Folder Structure (per module)

```
app/
  modules/
    questions/
      api/            # FastAPI routers, request/response DTOs
      application/     # use cases / services, orchestration logic
      domain/          # entities, value objects, domain services, ports (interfaces)
      infrastructure/   # repositories, ORM models, external client adapters
      tests/
        unit/
        integration/
  shared/
    config/           # settings (pydantic-settings), env loading
    observability/    # logging, tracing, metrics setup
    security/         # auth dependencies, RBAC/ABAC policy evaluation
  main.py             # composition root: DI wiring, app factory
```

- A module never imports another module's `infrastructure` or `domain` internals directly; cross-module interaction goes through a published `application` service interface or an async event.

## 4. Dependency Injection

- Composition root (`main.py` / a dedicated `container.py`) wires concrete adapters to ports at startup; application/domain code receives dependencies via constructor injection or FastAPI `Depends`, never by importing a concrete adapter directly.
- Ports are `Protocol` classes or `abc.ABC` defined in the domain/application layer; adapters implement them in infrastructure — enabling test doubles without a mocking framework reaching into internals.

## 4a. Feature Flags

- Flag checks go through a single `FeatureFlagPort` (ARCHITECTURE.md §5/§14) injected like any other dependency — never a direct call to the flag provider's SDK from application/domain code.
- A flag key follows `<module>.<capability>` naming (e.g., `llm_gateway.new_provider_canary`, `rag.reranker_v2`); flags are removed from code within one release cycle of reaching 100% rollout — a permanent flag masking dead code is treated as tech debt, not a valid long-term pattern.
- Flag-gated code paths still require full test coverage for both branches (flag on/off) per §8 — a flag is not an excuse to skip testing the "off" path.

## 5. Error Handling

- Domain/application code raises specific, typed exceptions (e.g., `AnswerGenerationFailed`, `InsufficientContextError`) — never generic `Exception`.
- A single API-layer exception handler maps domain exceptions to the standard error envelope and status code (API_SPEC.md §1); route handlers do not individually format error responses.
- External calls (LLM, OCR, vector store) are wrapped with retry (exponential backoff, bounded attempts) and circuit-breaking at the adapter layer — application code sees a clean port-level exception, not raw HTTP/SDK errors.

## 6. Logging

- Structured (JSON) logging only; every log line includes `correlation_id`, `user_id` (if authenticated), module, and level.
- No `print()` in application code; a shared logger factory from `shared/observability` is used everywhere.
- Log at the boundary (API entry/exit, external call entry/exit) rather than scattering logs through business logic.

## 7. Configuration

- All configuration via environment variables loaded through `pydantic-settings`, validated at startup (fail fast on missing/invalid config) — no hardcoded hosts, ports, or feature flags in code (Twelve-Factor, SRS.md §17).
- Secrets are never read directly from env in application code; they're resolved through the secrets-vault client at the infrastructure layer (SECURITY.md §3).

## 8. Testing

- Unit tests cover domain and application layers using in-memory fakes for ports (no real DB/network in unit tests).
- Integration tests exercise infrastructure adapters against real (containerized, e.g., via `testcontainers`) PostgreSQL/Redis/Qdrant instances — not mocked.
- Every new endpoint requires: a unit test for its use case, an integration test for its adapter(s), and a contract test against its OpenAPI schema.

## 9. Documentation

- Every public function/class in `application`/`domain` carries a docstring only when the *why* isn't obvious from the name/types (see general project convention) — no boilerplate docstrings restating the signature.
- Architectural decisions that deviate from this document or `ARCHITECTURE.md` require an update to the relevant doc in the same PR, not a follow-up.

## 10. Type Hints

- Full type hints on all function signatures; `mypy --strict` (or `pyright` strict mode) run in CI with zero tolerated errors on changed files.
- `Any` is disallowed except at a documented external-SDK boundary.

## 11. Pydantic

- Pydantic v2 for all DTOs (API request/response) and settings; `model_config = ConfigDict(extra="forbid")` on request DTOs to reject unexpected fields (defense-in-depth alongside SECURITY.md §5 input validation).
- Domain entities are plain Python classes/dataclasses, not Pydantic models — Pydantic stays at the API/infrastructure boundary, not inside domain logic.

## 12. SQLAlchemy

- SQLAlchemy 2.0 async ORM; all queries parameterized (no raw SQL string interpolation, SECURITY.md §5).
- Repository classes (infrastructure layer) are the only place ORM models/sessions are touched; application services depend on a `Repository` port, not a `Session` object.

## 13. FastAPI

- Routers contain only: request parsing (via DTOs), calling exactly one application service method, and mapping the result to a response DTO — no business logic, no direct DB/vector-store/LLM calls in a route handler (Claude.md coding rule).
- Dependency graph (`Depends`) used for auth, correlation-ID propagation, and DB session scoping.

## 14. Repository Pattern

- One repository per aggregate root (e.g., `QuestionRepository`, `ConversationRepository`); repositories expose domain-meaningful methods (`get_active_conversation(user_id)`), not generic CRUD passthroughs.
- For every tenant-scoped aggregate (`users`, `documents`, `conversations`, `audit_logs` — DATABASE.md §0/§2), `tenant_id` is a **mandatory, non-optional** parameter on every repository method that reads or writes that aggregate — never an optional filter a caller can forget to pass. This makes omitting the tenant scope a type error, not a runtime data leak (SECURITY.md §2a).

## 15. Service Pattern

- Application services encapsulate a single use case (`SubmitQuestionService`, `GenerateAnswerService`) and orchestrate calls across repositories/ports; they do not contain framework-specific code.

## 16. DTO Pattern

- API DTOs (Pydantic) are distinct from domain entities and from ORM models — three separate representations at each boundary, with explicit mapping functions between them, so a schema change at one layer doesn't silently ripple through the others.

## 17. API Versioning

- Per API_SPEC.md §14: URL path versioning, additive-only changes within a version, deprecation headers on superseded versions.

## 18. Performance Rules

- No N+1 queries — repository methods that return collections use explicit eager-loading/joins where needed; flagged in code review.
- Any new query against a high-traffic table (`questions`, `answers`, `chunks`) must include the `EXPLAIN ANALYZE` output in the PR description (DATABASE.md §9).
- Blocking I/O is never called from an async route/service without offloading to a thread pool.

## 19. Security Rules

- No raw SQL string interpolation; no secrets in code, config files, or logs; every admin-mutating endpoint must produce an audit log entry (SECURITY.md §7) as part of its use case, not bolted on separately.
- Any new external HTTP call (webhook delivery, OAuth callback) must validate the target against an allow-list (SECURITY.md §11, SSRF).

## 20. Git Workflow

- Trunk-based development with short-lived feature branches; branch names `feature/<ticket>-short-desc`, `fix/<ticket>-short-desc`.
- No direct commits to `main`; all changes via pull request.

## 21. Commit Messages

- Conventional Commits style: `feat: ...`, `fix: ...`, `refactor: ...`, `docs: ...`, `test: ...`, `chore: ...` — imperative mood, explain *why* in the body when not obvious from the diff.

## 22. Pull Request Rules

- One logical change per PR; PR description states the problem, the approach, and any explicitly out-of-scope follow-up.
- CI (see §23) must pass before merge; no `--no-verify`/skipped checks.

## 23. CI Requirements

- Pipeline stages, in order: lint (`ruff`) → type check (`mypy`/`pyright` strict) → unit tests → integration tests (containerized deps) → AI evaluation gate (for prompt/model config changes, `AI_PLATFORM.md` §3) → dependency/security scan (e.g., `pip-audit`/`safety` + container image scan) → build → (on merge to main) deploy to staging.
- The concrete GitHub Actions workflow implementing these stages is owned by `DEVOPS.md` §1 — this section defines the required stages and their order; that document defines the tool-level configuration.
- Any stage failure blocks merge; no manual override without a documented, time-boxed exception approved by a platform admin-equivalent reviewer.

## 24. Coverage Requirements

- Minimum 85% line coverage on `application` and `domain` layers per module; coverage on `infrastructure` measured but not gated as strictly (integration-test-dependent, environment-sensitive).

## 25. Best Practices

- Favor composition over inheritance; prefer small, single-responsibility services over large "manager" classes.
- Fail fast and explicitly — validate at the boundary (API layer) rather than defending against impossible states deep in domain logic.

## 26. Anti-Patterns (Rejected)

- Business logic inside FastAPI route handlers (Claude.md explicit rule).
- Direct instantiation of a concrete adapter (e.g., `OpenAIProviderAdapter()`) inside application/domain code instead of depending on its port.
- Prompts built via inline string concatenation in service code instead of the versioned `PromptRegistry` (RAG_DESIGN.md §7).
- Silent `except Exception: pass` swallowing errors instead of typed exceptions surfaced through the standard error envelope.
- God-object "manager" services that span multiple aggregate roots instead of composed, single-purpose services.
