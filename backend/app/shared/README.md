# app/shared

Small, dependency-free utility functions usable from any layer (they import nothing from `app.core`, `app.api`, or `app.infrastructure`).

| File | Responsibility |
|---|---|
| `utils/datetime_utils.py` | Timezone-aware "now" — the single source of truth for UTC timestamps |
| `utils/id_utils.py` | Entity ID generation strategy |
| `utils/pagination.py` | Opaque cursor encode/decode for cursor-based pagination |
