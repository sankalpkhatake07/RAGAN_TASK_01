# app/domain

The innermost layer (ARCHITECTURE.md §1). Zero imports from FastAPI, SQLAlchemy, or any vendor SDK.

| Path | Responsibility |
|---|---|
| `base_entity.py` | `BaseEntity`/`AggregateRoot` — plain dataclasses every future entity extends |
| `enums.py` | Structural enums reused across future modules (not business-specific enums) |
| `value_objects.py` | Small immutable value objects (`CorrelationId`) |
| `exceptions.py` | The exception hierarchy every business exception subclasses |
| `ports/` | Interfaces (`RepositoryPort`, `UnitOfWorkPort`, `FeatureFlagPort`, `RateLimiterPort`) implemented by `app.infrastructure` |

When a future business module adds an entity (e.g., `Question`), it extends `BaseEntity` and lives in that module's own `domain/` package — this package holds only what's genuinely shared across every future module.
