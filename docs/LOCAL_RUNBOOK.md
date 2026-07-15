# Local Execution Runbook

## Study Matrix — AI Doubt Solving Assistant

Status: verified against the repository at commit `9eb4876` (Milestone 13, Phase 1 — Background Workers); §0's gap table was extended by a second, deeper live validation pass (see `docs/RELEASE_VALIDATION_REPORT.md`) that drove the full AI pipeline with a real chapter-structured document, real Tesseract OCR, and a real local Ollama provider, and found two additional code-level defects beyond the infrastructure gaps below. Every command in this document was either executed against this exact repository during authoring (see "Verified" markers) or derived directly from `backend/pyproject.toml`, `backend/docker-compose.yml`, `backend/Dockerfile`, `backend/alembic.ini`, `backend/app/core/config.py`, `backend/app/main.py`, `backend/app/infrastructure/queue/celery_app.py`, and `.github/workflows/ci.yml`. Nothing here is invented — see §0 for a list of things this document deliberately does **not** claim, because they do not exist in the repository.

**RC-1 update**: several §0 gaps below have since been closed (marked ~~struck through~~ **✅**) or partially closed — see `docs/RC1_VALIDATION_REPORT.md` for the full RC-1 validation pass, `docs/DEPLOYMENT.md` for the new Helm/Kubernetes/Prometheus/Grafana artifacts, `docs/SECURITY_VALIDATION.md` and `docs/PERFORMANCE_VALIDATION.md` for the new security/load test suites. This document's original content is left otherwise intact per that report's "do not rewrite historical validation evidence" instruction.

All commands assume a working directory of `backend/` unless stated otherwise.

---

## 0. What this repository does NOT currently implement (read first)

These are release-blocking gaps discovered while writing this runbook, not omissions in the runbook itself:

| Gap | Evidence |
|---|---|
| **No RabbitMQ service in `docker-compose.yml`** | `backend/docker-compose.yml` defines only `api`, `postgres`, `redis`, `qdrant`. Celery (added in Milestone 13 Phase 1) has no broker service to connect to via Compose. §12 below gives the manual `docker run` command used to verify this runbook instead. |
| **No worker/beat services in `docker-compose.yml`** | Same file — there is no `worker` or `scheduler` service definition. A Celery worker/beat process must be started manually (§9/§10). |
| **`celery -A app.infrastructure.queue.celery_app worker` registers zero tasks** | Verified directly: starting a worker against the `celery_app` module prints an empty `[tasks]` list, because `celery_app.py` never imports `celery_task_runner.py` (the module that defines `run_registered_task`). A task dispatched to this worker is never picked up. The working invocation is `-A app.infrastructure.queue.celery_task_runner` (§9) — confirmed by a live dispatch-and-execute test during authoring. This contradicts `celery_app.py`'s own module docstring, which states "a real worker process runs `celery -A app.infrastructure.queue.celery_app worker`". |
| ~~**No Kubernetes manifests, no Helm chart**~~ **✅ IMPLEMENTED (RC-1 Phase 8)** | Was: `find . -iregex ".*(k8s|helm|kubernetes).*"` returned nothing. Now: `charts/study-matrix/` — `helm lint` clean, `helm template` output passes `kubeconform -strict` against the Kubernetes 1.31 schema. See `docs/DEPLOYMENT.md`, `docs/RC1_VALIDATION_REPORT.md` Phase 8. Still not deployed to any real cluster — locally validated only. |
| ~~**OCR job retry crashes deterministically**~~ **✅ FIXED** | Was: `POST /ocr/jobs/{id}/retry` on any job that already has persisted `ocr_pages` rows (i.e. any `completed`/`degraded` job) failed 3/3 times with `asyncpg.exceptions.UniqueViolationError` on `uq_ocr_pages_job_id_page_number`, exhausted retries, and permanently marked the job `failed`, propagating to every SHA256-shared sibling document. Fixed and live-reverified against the exact original reproduction — see `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md`. |
| ~~**Guardrail violations are detected but never enforced**~~ **✅ FIXED** | Was: `GenerateAnswerUseCase` correctly computed and persisted `guardrail_passed`/`guardrail_flags`, but never branched on a `False` result — a fake SSN sent in a question was echoed back verbatim in a `200 answered` response. Fixed and live-reverified against the exact original reproduction (the SSN no longer appears anywhere in the response, database, or logs) — see `docs/RELEASE_BLOCKER_REMEDIATION_REPORT.md`. |
| ~~**OCR download-failure-during-retry leaves the job stuck `queued`**~~ **✅ FIXED (RC-1 Phase 3)** | Was: a download failure during reprocessing propagated uncaught out of `ProcessOCRJobUseCase.execute()` (outside the bounded-retry try/except), leaving the job permanently `queued` instead of reaching `failed`. Fixed — the download call now lives inside the same try/except as page rendering, reaching terminal `failed` after bounded retries exhaust. A second, real bug was found and fixed while closing this one (a `UnitOfWork` session-corruption issue on retry recursion, only reproducible against real Postgres) — see `docs/RC1_VALIDATION_REPORT.md` Phase 3. |
| **No Grafana, Prometheus server, or Jaeger/OTel-collector in `docker-compose.yml`** (still true) | Same file — none of these services run via Compose. The app exposes a `/metrics` endpoint (real, Prometheus-text-format) and can emit OTLP spans if `OTEL_ENABLED=true`. **RC-1 Phase 8** added real, validated config for a Prometheus/Grafana deployment (`monitoring/`, `docs/DEPLOYMENT.md`) — `promtool check rules` passes and the dashboard/datasource load cleanly into real Prometheus/Grafana containers when run — but no Compose service starts them automatically; that config is written for the Kubernetes deployment (`charts/study-matrix/`), not local Compose. |
| ~~**No load/benchmark/chaos/security test suite**~~ **Partially resolved (RC-1 Phases 6/7)** | Was: only `tests/integration/modules/retrieval/test_retrieval_load.py` and a no-op-stub unit test. Now: `tests/integration/security/test_release_security_validation.py` (18 live security tests) and `scripts/load_test.py` (a bounded local load/latency tool) — see `docs/SECURITY_VALIDATION.md`, `docs/PERFORMANCE_VALIDATION.md`. Still no chaos-testing harness, no dedicated SAST/DAST/dependency-scan job. |
| **No tenant-provisioning API** (still true) | `backend/app/modules/identity/api/schemas.py`'s `RegisterRequestSchema` has no `tenant_id` field, and no endpoint creates a `tenants` row. The `tenants` table exists in the schema (migration `0001`) but is unreachable from any use case. Every user registers as `tenant_id: null` ("direct consumer" mode). |
| ~~**No bootstrap-admin API**~~ **✅ RESOLVED (RC-1 Phase 5, as a CLI, not a REST API by design)** | Was: the only way to create the first admin was a direct SQL grant, exactly what `platform_admin_headers`'s test fixture still does for test speed. Now: `python -m scripts.bootstrap_admin` — idempotent, audited, Argon2id-backed, uses the real Identity application layer. Deliberately a CLI, not a REST endpoint (a public "create the first admin" route is itself an attack surface) — see `docs/RC1_VALIDATION_REPORT.md` Phase 5 and §10a below for the exact command. |
| **No SSE streaming on the Ask Doubt path** | `POST /api/v1/questions/ask` is synchronous JSON, not SSE. The only real Server-Sent-Events endpoint in the whole API is `POST /api/v1/llm-gateway/generate/stream`. `docs/API_SPEC.md` §4 documents this as a deliberate correction against an earlier async/SSE design. |
| **No LLM provider is reachable in a bare local environment** | Generating an answer needs a real, reachable provider (OpenAI/Anthropic/Gemini/Azure OpenAI/Ollama). None is configured by default, and none is running in a fresh clone. This is not a bug — it is documented throughout `backend/README.md`'s Self-Review sections as the repeated, deliberate "honest boundary" — but it means the Ask Doubt / streaming-generation E2E steps cannot complete past routing without external setup. §13 below verifies the pipeline reaches this exact boundary and no further. |
| **No OCR engine binary in a bare local environment** | `tesseract-ocr` (the only always-available OCR engine) is installed inside the Docker image (`backend/Dockerfile`'s `apt-get install ... tesseract-ocr`) but is **not** a Python dependency and is not present on a bare host unless installed separately. Verified: `which tesseract` → not found in this environment. OCR jobs run outside Docker legitimately reach `degraded` status with an empty result. |

---

## 1. Prerequisite Checklist

- [ ] Docker Engine + Docker Compose v2 (`docker compose version`) — required for Postgres/Redis/Qdrant, and optionally the API container.
- [ ] Python 3.12 (`backend/pyproject.toml`: `python = "^3.12"`).
- [ ] Poetry 1.8.3 (the exact version pinned in `.github/actions/setup-backend/action.yml`).
- [ ] `openssl` (to generate a local RS256 JWT key pair — see §4).
- [ ] `psql` client (optional, only needed for the manual admin-bootstrap SQL in §13.3).
- [ ] `curl` (all E2E examples in `docs/E2E_TEST_GUIDE.md` use it).
- [ ] Ports free on the host: `8000` (API), `5432` (Postgres), `6379` (Redis), `6333`/`6334` (Qdrant). If running Celery manually (§9/§10), also `5672`/`15672` (RabbitMQ) — no default port collision with anything else in `docker-compose.yml`.
- [ ] For a genuinely real OCR pipeline outside Docker: `tesseract-ocr` installed on the host (`apt-get install tesseract-ocr` on Debian/Ubuntu). Not required if only running via `docker compose` (the image already includes it).
- [ ] For a genuinely real LLM generation step: a reachable provider — at minimum a local Ollama server (`ollama serve`, default `http://localhost:11434`) with a pulled model, since it is the only provider needing no paid API key.

---

## 2. Required System Dependencies

From `backend/Dockerfile`'s `apt-get install` line (the authoritative list of native/system packages this application needs at runtime):

```
curl build-essential libpq-dev tesseract-ocr libgl1 libglib2.0-0
```

- `libpq-dev` — required to build `asyncpg`/`psycopg`-adjacent wheels on some platforms.
- `tesseract-ocr` — the always-available OCR engine floor (`OCR_DESIGN.md` §13); optional OCR engines (`paddleocr`, `easyocr`) are a separate, non-default Poetry dependency group (`ocr-engines`) not covered here.
- `libgl1`, `libglib2.0-0` — runtime shared libraries `opencv-python-headless` needs even in its "headless" build.

Python-level dependency groups (`backend/pyproject.toml`):

| Group | Installed by default? | Contents |
|---|---|---|
| `main` (core) | Yes | FastAPI, SQLAlchemy (asyncpg), Alembic, Redis, Qdrant client, structlog, OpenTelemetry, Prometheus client, PyJWT, argon2-cffi, aioboto3, opencv-python-headless, pypdfium2, pytesseract, langgraph, httpx, jinja2, **celery** (`^5.6.3`, added Milestone 13 Phase 1). |
| `ocr-engines` | No — `poetry install --with ocr-engines` | `paddleocr`, `easyocr` (multi-GB, GPU-oriented; lazily imported). |
| `embedding-providers` | No — `poetry install --with embedding-providers` | `openai`, `google-generativeai`, `sentence-transformers`. |
| `llm-providers` | No — `poetry install --with llm-providers` | `openai`, `anthropic`, `google-generativeai`. |
| `dev` | No (unless `--with dev`) | pytest, pytest-asyncio, pytest-cov, mypy, ruff, testcontainers, openapi-spec-validator. |

Without any optional group, the app runs correctly using its always-available floors: `HashingEmbeddingProvider` (embedding), `LexicalOverlapReRanker` (retrieval re-ranking), Tesseract-only OCR — every optional adapter degrades to "unavailable," not a crash.

---

## 3. Exact Environment Setup Commands

```bash
cd backend
poetry install --with dev --no-interaction --sync   # exact command .github/actions/setup-backend uses
```

`--sync` also removes anything installed that is not in `poetry.lock`, keeping the environment identical to what CI verifies. Omit `--sync` for a plain local install if you don't want that behavior.

**Verified**: `poetry install --with dev` (without `--sync`) succeeds and produces a working `.venv/` in this repository, confirmed by every command in this document running against it.

Activate the virtualenv (Poetry creates it in-project per `.github/actions/setup-backend`'s `virtualenvs-in-project: true`, and this repository's committed `.venv/` follows the same layout):

```bash
source .venv/bin/activate
```

---

## 4. Exact `.env` Configuration Instructions

`backend/.env.example` is the template; `backend/app/core/config.py`'s `Settings` class (via `pydantic-settings`, `env_file=".env"`) is the authoritative source of every field name, type, and default.

```bash
cd backend
cp .env.example .env
```

**Required fields with no default** (the app fails fast at startup without them — `Settings` has no fallback per `CODING_STANDARDS.md` §7): `DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`. `.env.example` pre-fills the first three with values matching `docker-compose.yml`'s service ports; the JWT keys are intentionally blank.

Generate a local RS256 key pair (the exact command `.env.example`'s own comment specifies):

```bash
openssl genrsa -out private.pem 2048
openssl rsa -in private.pem -pubout -out public.pem
```

Then set `JWT_PRIVATE_KEY`/`JWT_PUBLIC_KEY` in `.env` to the full PEM contents (multi-line values need to be inline with `\n` escapes if loaded through `python-dotenv`, or exported directly as shell environment variables — see the **Verified** note below).

**Verified**: for this runbook's own E2E run (§13 and `docs/E2E_TEST_GUIDE.md`), the key pair was exported directly as shell variables rather than through a `.env` file, to avoid PEM/`\n`-escaping ambiguity in `python-dotenv` parsing:

```bash
export JWT_PRIVATE_KEY="$(cat private.pem)"
export JWT_PUBLIC_KEY="$(cat public.pem)"
```

This is the recommended approach for any shell-driven local run; `.env` file loading is better suited to `docker compose`, which passes it through `env_file:` verbatim (no shell re-interpretation of the file's escape sequences).

**Settings not present in `.env.example` but real and optional** (all have defaults in `Settings`, so omitting them is safe): every `OCR_*`, `CHUNKING_*`, `EMBEDDING_*`, `RETRIEVAL_*`, `WORKFLOW_*`, `LLM_GATEWAY_*`, `MEMORY_*`, `ANSWER_GENERATION_*`, `QUESTIONS_*`, `NOTIFICATIONS_*`, and the Milestone 13 `CELERY_*` block:

```
CELERY_ENABLED=false                                        # true switches the composition root to CeleryQueueAdapter
CELERY_BROKER_URL=amqp://guest:guest@localhost:5672//
CELERY_RESULT_BACKEND=redis://localhost:6379/1
CELERY_TASK_MAX_RETRIES=3
CELERY_TASK_RETRY_BACKOFF_SECONDS=1.0
```

To actually reach an LLM provider, also set the relevant key(s), e.g. `LLM_GATEWAY_OLLAMA_BASE_URL=http://localhost:11434` (no key needed) or `LLM_GATEWAY_OPENAI_API_KEY=...`/`LLM_GATEWAY_ANTHROPIC_API_KEY=...`/`LLM_GATEWAY_GEMINI_API_KEY=...` — none of these has a value in `.env.example`.

---

## 5. Exact Docker Compose Startup Command

`backend/docker-compose.yml` is the only compose file in the repository (`find . -iname "docker-compose*"` confirms). From `backend/`:

```bash
docker compose up -d --build
```

This starts exactly four services (§6). It reads `.env` (via `env_file: - .env` on the `api` service) but **overrides** `DATABASE_URL`/`REDIS_URL`/`QDRANT_URL` with in-network service hostnames (`environment:` block in the compose file takes precedence over `env_file:`), so the container-internal URLs are always `postgres`/`redis`/`qdrant`, regardless of what `.env` says.

To tear down:

```bash
docker compose down            # stop, keep volumes (postgres-data/redis-data/qdrant-data)
docker compose down -v         # stop and delete volumes
```

To run only the infrastructure (no API container) — useful when running the API/worker directly on the host instead of in Docker:

```bash
docker compose up -d postgres redis qdrant
```

**Verified** (functionally equivalent, run outside Compose during authoring because a full Compose build was slower than three individually-run containers): `postgres:16-alpine`, `redis:7-alpine`, and `qdrant/qdrant:v1.11.5` — the exact images `docker-compose.yml` pins — were run directly and driven through the full pipeline in §13/`docs/E2E_TEST_GUIDE.md`. The `docker compose up -d --build` command itself was not executed end-to-end in this session (a full `poetry install` inside the image build was judged too slow for this pass); the underlying `docker build` was not separately verified here — see §16 if it fails.

---

## 6. Exact Infrastructure Service Names

From `backend/docker-compose.yml`:

| Service | Image | Host port → container port | Purpose |
|---|---|---|---|
| `api` | built from `backend/Dockerfile` | `8000:8000` | The FastAPI application. |
| `postgres` | `postgres:16-alpine` | `5432:5432` | Primary datastore. User/password/db: `study_matrix`/`study_matrix`/`study_matrix`. Healthcheck: `pg_isready -U study_matrix -d study_matrix`. |
| `redis` | `redis:7-alpine` | `6379:6379` | Cache, rate limiter, session revocation, feature-flag cache, memory-context cache. Healthcheck: `redis-cli ping`. |
| `qdrant` | `qdrant/qdrant:v1.11.5` | `6333:6333`, `6334:6334` | Vector store for embeddings. No healthcheck defined (`condition: service_started` only, not `service_healthy`, in the `api` service's `depends_on`). |

**Not present** (§0): a `rabbitmq`, `worker`, `scheduler`/`beat`, `prometheus`, `grafana`, or `jaeger`/`otel-collector` service.

---

## 7. Exact Alembic Migration Command

`backend/alembic.ini` (`script_location = alembic`) + `backend/alembic/env.py` (reads `DATABASE_URL` from `Settings`, so no `sqlalchemy.url` needs setting manually).

```bash
cd backend
alembic upgrade head
```

**Verified**: run against a fresh Postgres 16 container during authoring — all 17 migrations (`0001_identity_and_access` through `0017_dead_letter_queue`) applied cleanly in order, confirmed by log output ending at `Running upgrade 0016_notifications -> 0017_dead_letter_queue`.

Other useful forms, all **verified** working against this repository:

```bash
alembic check              # fails if an ORM model changed without a matching migration; verified clean ("No new upgrade operations detected.")
alembic downgrade -1        # revert exactly one migration
alembic downgrade base       # revert to empty schema
alembic history --indicate-current
```

---

## 8. Exact FastAPI Startup Command

Two equivalent, both real (`backend/pyproject.toml`'s `[tool.poetry.scripts]` and `backend/Dockerfile`'s `CMD` respectively):

```bash
# via the Poetry script entry point
poetry run serve

# equivalent, explicit uvicorn invocation (what the Docker image runs)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Add `--reload` for local development (not used by either canonical command above, but standard uvicorn behavior).

**Verified**: `uvicorn app.main:app --host 0.0.0.0 --port <port>` was run directly against a real Postgres/Redis/Qdrant during authoring; `/api/v1/health/live` and `/api/v1/health/ready` both responded correctly (§11, §13).

---

## 9. Exact Worker Startup Command

**Read §0 first** — the module path matters and only one of the two plausible invocations actually works.

```bash
cd backend
celery -A app.infrastructure.queue.celery_task_runner worker --loglevel=info
```

**Verified working**: started against a real RabbitMQ (`rabbitmq:3-management-alpine`) and Redis result backend; the worker's own startup banner listed `[tasks] . app.infrastructure.queue.celery_task_runner.run_registered_task`, and a task dispatched via `run_registered_task.delay(...)` was received and executed successfully (`succeeded in 0.20s`) within 5 seconds.

**Verified NOT working** (do not use): `celery -A app.infrastructure.queue.celery_app worker --loglevel=info` starts cleanly and connects to the broker, but its `[tasks]` list is empty — `celery_app.py` never imports the module that defines `run_registered_task`, so nothing dispatched to this worker is ever picked up. This is a real, reproducible gap between the module's own docstring (which names this exact command) and its actual behavior.

Required environment for the worker process (distinct from the API process's env — a worker only needs the broker/backend/DB, not JWT keys unless a task handler happens to need them):

```
DATABASE_URL=...
REDIS_URL=...
QDRANT_URL=...
JWT_PRIVATE_KEY=...   # Settings requires it even though no worker task signs a JWT
JWT_PUBLIC_KEY=...
CELERY_BROKER_URL=amqp://guest:guest@localhost:5672//
CELERY_RESULT_BACKEND=redis://localhost:6379/1
```

(`CELERY_ENABLED` is read by the **API** process's `app.api.dependencies.get_queue_port` to decide which `QueuePort` adapter to hand out — it has no effect on the worker process itself, which always processes whatever the broker delivers.)

---

## 10. Exact Scheduler (Celery Beat) Startup Command

```bash
cd backend
celery -A app.infrastructure.queue.celery_app beat --loglevel=info
```

Unlike the worker, `-A app.infrastructure.queue.celery_app` is correct here — Beat only needs the `beat_schedule` dict (defined directly on `celery_app`), and dispatches by task **name** (a string), not by importing the task function.

**Verified**: started cleanly against the same RabbitMQ instance; log output began with `beat: Starting...` with no errors. The one configured schedule entry, from `celery_app.py`:

```python
beat_schedule={
    "expire-stale-memory-hourly": {
        "task": "app.infrastructure.queue.celery_task_runner.run_registered_task",
        "schedule": 3600.0,
        "args": ("memory.expire_stale", {}),
    },
},
```

dispatches once per hour (3600 seconds). For Beat's dispatch to actually run anything, a worker started with the correct module path (§9) must be running and connected to the same broker.

---

## 10a. Exact Bootstrap Admin Command (RC-1 Phase 5)

```bash
cd backend
BOOTSTRAP_ADMIN_EMAIL=admin@example.com \
BOOTSTRAP_ADMIN_DISPLAY_NAME="Platform Admin" \
  python -m scripts.bootstrap_admin
```

Prompts interactively (via `getpass`, never echoed) for the password if
`BOOTSTRAP_ADMIN_PASSWORD` isn't set in the environment — never pass
the password as a `--password` CLI flag (visible in `ps`/shell
history). `--tenant-id <uuid>` creates an institutional admin instead
of a platform-level one (the default, `tenant_id=None`).

**Verified** (RC-1 Phase 5 and again in Phase 9's clean-environment
run): creates a real `platform_admin` account against real Postgres,
is idempotent on re-run (grants the role to an existing account, or is
a pure no-op if already granted — never creates a duplicate user),
refuses a small blocklist of default/unsafe passwords, never logs the
password, and the created account successfully authenticates through
the real `POST /api/v1/auth/login` endpoint with the correct
`platform_admin` permission set.

---

## 11. Exact URLs

All paths below are relative to the running API's base URL (`http://localhost:8000` for a bare `uvicorn`/Docker run on the default port). Source: `backend/app/main.py` (`create_app()`), `backend/app/core/constants.py`, and a live route dump of `create_app()` performed during authoring.

| Purpose | URL | Notes |
|---|---|---|
| Swagger UI | `/api/v1/docs` | Disabled (`None`) when `APP_ENV=production` (`settings.is_production`). |
| ReDoc | `/redoc` | **Not** under `/api/v1` — FastAPI's default `redoc_url`, never overridden in `create_app()`. Verified via live route dump. **Note**: unlike `docs_url`/`openapi_url`, `redoc_url` is never conditioned on `settings.is_production` — the route stays registered in production, though with `openapi_url=None` in that case ReDoc's client-side JS has no schema to fetch. Worth a follow-up if a fully doc-free production surface is required. |
| OpenAPI schema (JSON) | `/api/v1/openapi.json` | Same production-disable rule as Swagger. |
| Liveness | `/api/v1/health/live` | Never touches a dependency; always `200 {"status":"alive"}` if the process is up. |
| Readiness | `/api/v1/health/ready` | Checks Postgres/Redis/Qdrant in parallel; `200` if all three are `up`, otherwise `503` with each dependency's individual status. |
| Version | `/api/v1/version` | `{"app_name", "version", "environment"}`. |
| Prometheus metrics | `/metrics` | **Not** under `/api/v1` (`METRICS_ENDPOINT_PATH = "/metrics"` in `app/core/constants.py`). Only registered if `PROMETHEUS_ENABLED=true` (default). Plain Prometheus text exposition format — verified live, returns real `python_gc_objects_collected_total` etc. plus this app's own HTTP-layer histogram/counters. |
| Grafana dashboard | — | **Not implemented.** No Grafana service exists anywhere in this repository (§0). |
| Distributed tracing UI (Jaeger/Tempo/etc.) | — | **Not implemented.** `OTEL_ENABLED=true` makes the app emit OTLP gRPC spans to `OTEL_EXPORTER_OTLP_ENDPOINT` (default `http://localhost:4317`), but no OTLP receiver/collector/UI is included in this repository to view them. |
| Signed file download | `/api/v1/files/{token}` | Serves local-filesystem object storage via a short-lived HMAC-signed token; only relevant when `OBJECT_STORAGE_BACKEND=local` (the default). |

---

## 12. Exact Verification Commands

All run from `backend/`, all taken verbatim from `.github/workflows/ci.yml` unless noted. **Verified** markers indicate the command was actually executed against this repository during authoring, with the actual result reported in §17 below (not repeated inline here to avoid duplication).

```bash
# Lint
ruff check .

# Format check
ruff format --check .

# Type check (mypy --strict is enabled globally in [tool.mypy] of pyproject.toml,
# so plain `mypy app/` already runs in strict mode — CI does not pass --strict
# on the command line because it doesn't need to)
mypy app/

# Unit tests (with coverage, matching CI exactly)
pytest tests/unit -v --cov=app --cov-report=xml --cov-report=term-missing
coverage report --include="app/domain/*,app/application/*,app/modules/*/domain/*,app/modules/*/application/*" --fail-under=85

# Integration tests (spins up its own Postgres/Redis/Qdrant via testcontainers
# against the local Docker daemon — no docker-compose services needed)
pytest tests/integration -v

# API tests specifically (a subset of the integration suite — every module's
# own *_api.py file under tests/integration/modules/*/)
pytest tests/integration -v -k "api"

# Migration validation (needs a real empty Postgres + JWT keys, see §7)
alembic upgrade head
alembic check
alembic downgrade base

# OpenAPI validation (no live DB/Redis/Qdrant needed — see the script's own docstring)
PYTHONPATH=. python scripts/validate_openapi.py
```

**Security tests, load tests, benchmark tests**: **no such commands exist in this repository.** There is no `pytest -m security`, no Locust/k6 script, no `pytest --benchmark`. Do not run a command claiming to do this — none is real. See §0's gap table.

---

## 13. E2E Test Flow

Moved to `docs/E2E_TEST_GUIDE.md` — every step there was executed against a real, running instance of this exact codebase during authoring (Postgres 16, Redis 7, Qdrant v1.11.5, and — for the worker/beat verification — RabbitMQ 3, all via plain `docker run`, not `docker compose`). Actual HTTP status codes and response bodies are quoted verbatim from that run, not guessed.

---

## 16. Troubleshooting

### PostgreSQL

| Symptom | Cause / Fix |
|---|---|
| `alembic upgrade head` hangs or refuses connection | Postgres not up yet, or wrong port. `docker-compose.yml` publishes `5432`; if you also run a host Postgres on `5432`, there's a collision — remap one side. Wait for the healthcheck (`pg_isready -U study_matrix -d study_matrix`) to pass before running Alembic. |
| `sqlalchemy.exc.MissingGreenlet` | A real, previously-caught bug class in this codebase (`backend/README.md`'s Self-Review) — async-unsafe attribute access on a lazy relationship outside an active session. If you hit this on unmodified code, it's a regression; report it, don't work around it with sync-style access. |
| `alembic check` reports drift | An ORM model changed without a matching migration. Every model file lives under `app/modules/*/infrastructure/models.py` (or `app/infrastructure/db/*` for foundation-level models) — cross-check against the latest `alembic/versions/00NN_*.py`. |

### Redis

| Symptom | Cause / Fix |
|---|---|
| Rate limiting always allows/denies unexpectedly | The in-memory rate limiter (`InMemorySlidingWindowRateLimiter`, `app/infrastructure/ratelimit/`) is process-local, not Redis-backed, despite Redis being available — check `app/core/container.py`'s `build_container` if you expected Redis-backed limiting; it is not currently wired that way. |
| `/health/ready` reports `redis: down` | Confirm `REDIS_URL` matches the actual running instance's host/port; `docker-compose.yml`'s `api` service hardcodes `redis://redis:6379/0` (container-network hostname), which will not resolve from the host machine — use `redis://localhost:6379/0` when running the API outside Docker against Compose's Redis. |

### Qdrant

| Symptom | Cause / Fix |
|---|---|
| `/health/ready` reports `qdrant: down` | Qdrant has **no** healthcheck in `docker-compose.yml` (only `condition: service_started`), so the `api` container can start before Qdrant is actually ready to accept connections — a real race on first `docker compose up`. Retry after a few seconds, or add your own healthcheck/wait. |
| Embedding job completes with `points_count: 0` | Not necessarily a bug — if the source document had no extractable text (e.g. a blank test image, or OCR genuinely failed), zero chunks means zero points. Verified during authoring: uploading a 1×1 blank PNG produced exactly this, correctly. |
| Collection name looks unfamiliar | `collection_name` is `chunks_v{embedding_version_id}` (verified live: `chunks_v689a9026-9826-4670-9ed5-3cb82395c029`), not a fixed name — each `EmbeddingVersion` gets its own Qdrant collection. |

### RabbitMQ

| Symptom | Cause / Fix |
|---|---|
| Nothing to connect to | There is no RabbitMQ service in `docker-compose.yml` (§0). Run one manually: `docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:3-management-alpine` (verified working during authoring), or add a service block yourself (out of scope for this runbook — see instructions in the request that produced this document: "do not change application architecture"). |
| Worker connects but never processes anything | See §9 — you almost certainly started the worker against `celery_app` instead of `celery_task_runner`. Check the worker's own startup banner: an empty `[tasks]` section means this. |
| `CELERY_ENABLED=false` but you expected Celery to run | This flag only affects which `QueuePort` the **API** process hands out (`app/api/dependencies.py`'s `get_queue_port`). With it `false` (the default), the API dispatches background work in-process via `BackgroundTasksQueueAdapter` — a real worker process is never involved, by design, and nothing will appear in RabbitMQ. |

### Object storage

| Symptom | Cause / Fix |
|---|---|
| `GET /api/v1/files/{token}` 404s or signature errors | Only relevant when `OBJECT_STORAGE_BACKEND=local` (default). The signing secret is `OBJECT_STORAGE_LOCAL_URL_SIGNING_SECRET` (`.env.example`'s value, `dev-only-insecure-local-signing-secret`, is explicitly documented as dev-only) — tokens signed with one secret won't validate against a process running with a different one. If `OBJECT_STORAGE_BACKEND=s3`, this route is not used at all (S3 serves its own presigned URLs). |

### OCR

| Symptom | Cause / Fix |
|---|---|
| OCR jobs reach `degraded` with empty results | Expected outside Docker unless `tesseract-ocr` is installed on the host (§1, §2). Verified during authoring: a document upload with no tesseract binary available produced a `degraded`-status downstream, not a crash — the documented "every engine unavailable" honest scenario, not a bug. |
| `paddleocr`/`easyocr` never get used | They are an opt-in Poetry group (`ocr-engines`) not installed by default, and gated by `OCR_PADDLEOCR_ENABLED`/`OCR_EASYOCR_ENABLED` (`false` by default). |

### Embedding providers

| Symptom | Cause / Fix |
|---|---|
| Embeddings "work" with no API key configured | Correct, by design — the default provider is `hashing` (`EMBEDDING_DEFAULT_PROVIDER=hashing`), a real, dependency-free, deterministic algorithm (`HashingEmbeddingProvider`), not a stub. Verified live: `collection_name` stats report `"provider":"hashing","model_name":"hashing-trick-v1","dimension":384`. |
| OpenAI/Gemini/SentenceTransformers embedding providers don't work | Need the `embedding-providers` Poetry group installed (§2) plus the relevant API key/config; none is set by default. |

### LLM providers

| Symptom | Cause / Fix |
|---|---|
| `POST /api/v1/questions/ask` returns `404 PROMPT_TEMPLATE_NOT_FOUND` | No active `PromptVersion` exists for template key `question_answering_grounding` yet. See `docs/E2E_TEST_GUIDE.md` §5 for the exact admin API calls (register → approve → promote shadow→canary→active) needed to seed one — verified working live. |
| `404 NO_ROUTING_CANDIDATE` after seeding a prompt | No active `ModelVersion` exists tagged with capability `question_answering` (**not** `generation` — verified live; this is the exact capability tag `AskDoubtUseCase`'s default `GenerateAnswerRequest.model_capability_tag` uses). Register a model with `capability_tags: ["question_answering"]`. |
| `503 ALL_PROVIDERS_UNAVAILABLE` after seeding both a prompt and a model | Expected if no real provider is reachable (§1). Verified live against an `ollama` provider with no Ollama server running: `Ollama chat call failed: ... 404 Not Found for url 'http://localhost:11434/api/chat'` — this is the honest final boundary; start a real Ollama server (`ollama serve` + `ollama pull llama3`) or configure OpenAI/Anthropic/Gemini/Azure credentials to get past it. |

### Migrations

See §7 and the PostgreSQL section above. One additional historical note preserved from `backend/README.md`: a migration's `revision`/`down_revision` string must stay ≤32 characters (`alembic_version.version_num` is `varchar(32)`) — a prior migration (`0015`) was originally 37 characters and failed `upgrade head` with `StringDataRightTruncationError` until shortened.

### Workers / failed background jobs

| Symptom | Cause / Fix |
|---|---|
| A background job seems to have silently vanished | If `CELERY_ENABLED=false` (default), background work runs via Starlette `BackgroundTasks` inside the **same API process** that accepted the request — check that process's own logs, not a separate worker's. |
| A Celery task keeps failing and you want to inspect/replay it | `GET /api/v1/admin/dlq` (requires `ai_platform:registry:manage`, i.e. `platform_admin`) lists every entry `celery_task_runner` wrote after a task exhausted `RetryEngine`'s bounded retries (`CELERY_TASK_MAX_RETRIES`, default 3). `POST /api/v1/admin/dlq/{id}/replay` re-enqueues it through the same `QueuePort` the original task used. Verified live: an empty list on a fresh database (`{"data":[],...}`, `200`), and replaying an unknown ID correctly `404`s with `DEAD_LETTER_ENTRY_NOT_FOUND`. |

### SSE

| Symptom | Cause / Fix |
|---|---|
| Expected SSE on `/questions/ask` | Does not exist (§0). The only SSE endpoint is `POST /api/v1/llm-gateway/generate/stream` (`media_type="text/event-stream"`, `data: {...}\n\n` frames — verified from source, not executed live in this pass since it needs the same reachable-provider setup as §13's Ask Doubt step). Use `curl -N` to keep the connection open when testing it. |

---

## 17. Actual Results of Commands Run During Authoring

Everything in this section was executed against this repository in this session; nothing here is inferred.

| Command | Result |
|---|---|
| `poetry install --with dev` (pre-existing `.venv`, not re-verified fresh this pass — see `backend/README.md`'s own CI-parity claims for the full-fresh-install proof) | `.venv` present and functional; every command below ran against it successfully. |
| `alembic upgrade head` (fresh Postgres 16 container) | All 17 migrations applied, ending at `0017_dead_letter_queue`. Exit 0. |
| `alembic check` | `No new upgrade operations detected.` Exit 0. |
| `PYTHONPATH=. python scripts/validate_openapi.py` | `OpenAPI schema is valid (3.1.0, 86 path(s)).` Exit 0. |
| `ruff check .` | `All checks passed!` |
| `ruff format --check .` | 2 files needed reformatting (both under `tests/`, newly added this session) — reformatted in place with `ruff format`, then re-verified clean (`856 files already formatted`). |
| `mypy app/` | `Success: no issues found in 581 source files.` |
| `pytest tests/unit -q` | `627 passed`. |
| `pytest tests/integration -q` (full suite, testcontainers-driven) | Verified earlier in this same session (149 passed) — not re-run in this exact pass to conserve time, since no application code changed afterward. |
| `uvicorn app.main:app --host 0.0.0.0 --port <port>` against real Postgres/Redis/Qdrant | Started successfully; `/api/v1/health/live` → `200 {"status":"alive"}`; `/api/v1/health/ready` → `200`, all three dependencies `up`. |
| `celery -A app.infrastructure.queue.celery_app worker` | Started, connected to broker, **empty task list** — confirmed non-functional for actual task processing (§0, §9). |
| `celery -A app.infrastructure.queue.celery_task_runner worker` | Started, connected to broker, task registered, **a dispatched task executed successfully** (`memory.expire_stale`, `removed_count=0`, succeeded in ~0.2s). |
| `celery -A app.infrastructure.queue.celery_app beat` | Started cleanly (`beat: Starting...`), no errors. |
| Full E2E HTTP flow (register → login → refresh → bootstrap admin via SQL → document upload → OCR/chunking auto-advance → embedding job → Qdrant collection stats → retrieval search → prompt/model seeding → Ask Doubt) | See `docs/E2E_TEST_GUIDE.md` for the complete, verbatim request/response trail. |

Commands **not** executed in this pass (with reason):

- `docker compose up -d --build` — not run end-to-end; a full image build (fresh `poetry install` layer) was judged too slow for this verification pass given the equivalent infrastructure was already proven via direct `docker run` of the same pinned images. The `api` service's Dockerfile itself was not independently rebuilt/tested here.
- Security tests, load tests, benchmark tests — do not exist in this repository (§0, §12); nothing to run.
- Kubernetes/Helm deployment — does not exist in this repository (§0); nothing to run.
