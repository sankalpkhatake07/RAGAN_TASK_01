# app/core

Cross-cutting concerns that every layer depends on, but that depend on nothing business-specific:

| File | Responsibility |
|---|---|
| `config.py` | `Settings` — validated, fail-fast environment configuration (CODING_STANDARDS.md §7) |
| `constants.py` | Header names, pagination defaults, and other shared literals |
| `exceptions.py` | Startup/infrastructure-level exceptions (distinct from `app.domain.exceptions`) |
| `logging.py` | structlog bootstrap; the only place logging is configured |
| `telemetry.py` | OpenTelemetry tracing bootstrap |
| `metrics.py` | Prometheus metrics bootstrap and HTTP middleware |
| `container.py` | Composition root — constructs every infrastructure singleton once |
| `lifespan.py` | FastAPI lifespan wiring `container.py` into app startup/shutdown |

Nothing here imports from `app.api` or any future `app.modules.*` package — dependencies point inward only.
