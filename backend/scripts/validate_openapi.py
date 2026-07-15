"""Validate the app's generated OpenAPI schema against the OpenAPI spec.

Used by CI (`.github/workflows/ci.yml`, the `openapi-validation` job) to
catch schema-breaking mistakes (a bad response_model, a DTO that can't be
serialized to a JSON Schema, etc.) before they reach a client that
consumes `/api/v1/openapi.json` (API_SPEC.md §17).

Deliberately does not require a live database/Redis/Qdrant: constructing
the FastAPI app and introspecting its routes never touches those
dependencies (they're only opened in the `lifespan`, see
`app.core.lifespan`), so this only needs config values that are
well-formed enough for `Settings` to validate, not reachable.
"""

import os
import sys

os.environ.setdefault("APP_ENV", "local")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://validate:validate@localhost:5432/validate"
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("QDRANT_URL", "http://localhost:6333")
os.environ.setdefault("OTEL_ENABLED", "false")
# Never parsed as real PEM here: the RS256 signer (which does require a
# well-formed key pair) is only constructed in the `lifespan`, not at
# `create_app()`/`app.openapi()` time — `Settings` just needs non-empty
# strings to validate.
os.environ.setdefault("JWT_PRIVATE_KEY", "not-a-real-key-only-needed-for-schema-validation")
os.environ.setdefault("JWT_PUBLIC_KEY", "not-a-real-key-only-needed-for-schema-validation")

from openapi_spec_validator import validate  # noqa: E402
from openapi_spec_validator.readers import read_from_filename  # noqa: E402

from app.main import create_app  # noqa: E402


def main() -> int:
    app = create_app()
    schema = app.openapi()

    import json
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tmp:
        json.dump(schema, tmp)
        tmp_path = tmp.name

    try:
        spec_dict, _base_uri = read_from_filename(tmp_path)
        validate(spec_dict)
    finally:
        os.remove(tmp_path)

    route_count = len(schema.get("paths", {}))
    print(f"OpenAPI schema is valid ({schema.get('openapi')}, {route_count} path(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
