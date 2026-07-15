# app/infrastructure

Adapters implementing the ports declared in `app.domain.ports` (ARCHITECTURE.md §5).

| Path | Responsibility |
|---|---|
| `db/` | Async SQLAlchemy engine/session (`session.py`), declarative `Base` (`base.py`), generic repository (`repository.py`) and unit-of-work (`uow.py`) implementations |
| `cache/` | Redis client factory and liveness ping |
| `vectorstore/` | Qdrant client factory and liveness ping |
| `ratelimit/` | `RateLimiterPort`'s default in-memory sliding-window adapter |
| `observability/` | Custom structlog processors used by `app.core.logging` |

Every adapter here is swappable behind its port without any call site changing — e.g., the in-memory rate limiter can be replaced by a Redis-backed one by adding a new class here and changing one line in `app.core.container`.
