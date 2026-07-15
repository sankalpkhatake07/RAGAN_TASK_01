# app/modules/ai_platform

Model Registry and Prompt Registry (Milestone 3) — `AI_PLATFORM.md` §1/§2's single source of truth for what models/prompts exist and their rollout status, following `CODING_STANDARDS.md` §3's `api/application/domain/infrastructure` layout.

| Path | Responsibility |
|---|---|
| `domain/` | `AIModel`/`ModelVersion`/`PromptTemplate`/`PromptVersion` entities, `RolloutStatus`/`AuditAction` enums, the exception hierarchy, and every repository port. `domain/services/rollout_transitions.py` is the single shared state-machine validator both `ModelVersion.promote()` and `PromptVersion.promote()` call — the two entities cannot independently drift on what a legal transition is. |
| `application/use_cases/` | One use case per operation, split into `model_use_cases.py` and `prompt_use_cases.py`. Each owns exactly one `AIPlatformUnitOfWork` transaction and writes its audit trail inside it. |
| `infrastructure/` | `models.py` (SQLAlchemy ORM for `models`/`model_versions`/`prompt_templates`/`prompt_versions`), `repositories.py` (implements every domain repository port), `unit_of_work.py` (`AIPlatformUnitOfWork`, bundling four module-local repositories plus the foundation-level, shared `AuditLogRepository`). |
| `api/` | `router.py` (all `/admin/models` and `/admin/prompts` routes, `Permission.AI_PLATFORM_MANAGE`-gated), `schemas.py` (Pydantic DTOs), `dependencies.py` (per-request use case construction). |

## Two rollout invariants, deliberately asymmetric

`ModelVersion` allows multiple simultaneously-`active` entries — the Multi-LLM Gateway (Milestone 7) is expected to route/fail over across several active providers/models. `PromptVersion` allows at most one `active` entry per template — prompt resolution must be deterministic (a caller asking "give me the active prompt for `key`" needs exactly one answer). The first invariant needs no enforcement beyond the shared state machine; the second is enforced by `PromotePromptVersionUseCase`, which checks `get_active_for_template()` for a live conflicting version before allowing a promotion to `active`, raising `PromptVersionAlreadyActiveError` (409) if one exists.

## Why `AuditLogRepository` is not defined in this module

`audit_logs` is a single, platform-wide table (`DATABASE.md` §7) — relocating its owning entity/port/repository from `app.modules.identity` to `app.domain`/`app.infrastructure.db` in this same milestone is what lets `AIPlatformUnitOfWork.audit_logs` (and `FeatureFlagsUnitOfWork.audit_logs`) reuse it without importing another module's internals (CODING_STANDARDS.md §3). See `app.domain.audit_log_entry`'s module docstring for the full rationale.

## No speculative cross-module resolution port

Milestone 7 (Multi-LLM Gateway) will be this module's first real consumer. Rather than a domain port with a single implementation and no consumer yet, Milestone 7 will inject this module's own use cases directly (`ListModelVersionsUseCase`, a future `ListActiveModelVersionsForCapabilityUseCase`) — CODING_STANDARDS.md §3's "published application service interface," not a premature domain-port abstraction.
