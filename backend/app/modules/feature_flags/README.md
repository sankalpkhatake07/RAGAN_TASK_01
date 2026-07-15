# app/modules/feature_flags

Feature Flag service (Milestone 3) — provides the first concrete implementation of the `FeatureFlagPort` Milestone 1 defined but never wired (`app.domain.ports.feature_flag_port`), following `CODING_STANDARDS.md` §3's `api/application/domain/infrastructure` layout.

| Path | Responsibility |
|---|---|
| `domain/` | `FeatureFlag` aggregate (with `FlagAssignment` value objects owned directly, no separate repository), `AuditAction` enum, the exception hierarchy, and `FeatureFlagRepositoryPort`. `FeatureFlag.evaluate()` is pure, I/O-free domain logic — an assignment for the targeting key wins, otherwise the flag's default applies. |
| `application/use_cases/` | `UpsertFeatureFlagUseCase`, `SetFlagAssignmentUseCase`, `RemoveFlagAssignmentUseCase`, `GetFeatureFlagUseCase`, `ListFeatureFlagsUseCase`. Each owns exactly one `FeatureFlagsUnitOfWork` transaction, writes its audit trail inside it, and — for every mutation — calls `FeatureFlagPort.invalidate()` after committing so the Redis cache reflects the change immediately rather than waiting out its TTL. |
| `infrastructure/` | `models.py` (SQLAlchemy ORM for `feature_flags`/`feature_flag_assignments`), `repositories.py` (`FeatureFlagRepository` — loads/saves a flag and its assignments as one unit), `unit_of_work.py` (`FeatureFlagsUnitOfWork`), `redis_feature_flag_adapter.py` (`RedisFeatureFlagAdapter`, the first concrete `FeatureFlagPort`). |
| `api/` | `router.py` (all `/admin/flags` routes, `Permission.FEATURE_FLAGS_MANAGE`-gated), `schemas.py` (Pydantic DTOs), `dependencies.py` (per-request use case construction). |

## Why one Redis key per flag, not per `(flag, targeting_key)`

`DATABASE.md` §10 documents exactly one key shape, `flag:{flag_key}`, TTL 30s. `RedisFeatureFlagAdapter` caches the whole flag (default + every assignment) as one JSON blob and evaluates the targeting key locally against the cached payload — a cache hit is always a single `GET` regardless of how many cohort overrides exist, and it matches the documented key shape exactly rather than inventing a per-targeting-key key space.

## Why assignments have no repository of their own

A targeting-key override has no meaning or lifecycle apart from its flag — nothing ever fetches "assignment #123" independently. `FeatureFlag` is therefore modeled as a true DDD aggregate root (CODING_STANDARDS.md §14: one repository per aggregate root), with `FeatureFlagRepository.save()` diffing the assignment list (added/changed/removed) transactionally against its parent flag.

## Why `AuditLogRepository` is not defined in this module

Same rationale as `app.modules.ai_platform`: `audit_logs` is a single, platform-wide table (`DATABASE.md` §7), relocated to `app.domain`/`app.infrastructure.db` in this milestone specifically so a second (and third) module could reuse it without importing Identity's internals (CODING_STANDARDS.md §3).
