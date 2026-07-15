# app/api

FastAPI routers, middleware, request/response DTOs, and the exception-handling boundary.

| Path | Responsibility |
|---|---|
| `dependencies.py` | Shared `Depends` providers resolving from the composition root (`request.app.state.container`) |
| `exception_handlers.py` | Maps every `DomainError` to the standard error envelope — the only place errors are formatted |
| `middleware/` | Correlation/request-ID resolution, security headers, rate limiting |
| `schemas/` | Pydantic DTOs: response envelope, pagination, health/version shapes |
| `v1/` | Versioned routers (health, version) aggregated in `router.py` |

Route handlers contain only request parsing, one application-service call, and response mapping (CODING_STANDARDS.md §13) — no business logic and no direct database/cache/vector-store access.
