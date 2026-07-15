# Deployment Guide

## Study Matrix — AI Doubt Solving Assistant

Covers the Kubernetes/Helm/Prometheus/Grafana deployment artifacts
added in RC-1 Phase 8 (`docs/RC1_VALIDATION_REPORT.md`). These did not
exist before RC-1 — `docs/ARCHITECTURE.md`/`docs/DEVOPS.md` document
Kubernetes as the frozen target architecture, but no chart or manifest
existed in the repository until this pass. Everything below was
validated locally (`helm lint`, `helm template` + `kubeconform -strict`
against the Kubernetes 1.31 schema, a real Prometheus loading the alert
rules, a real Grafana importing the dashboard) — no real cluster or
cloud deployment has been attempted.

## Chart layout

```
charts/study-matrix/
  Chart.yaml
  values.yaml
  templates/
    api/          deployment.yaml, service.yaml, hpa.yaml, pdb.yaml
    worker/        deployment.yaml, pdb.yaml, keda-scaledobject.yaml
    scheduler/     deployment.yaml
    ingress/       ingress.yaml
    config/        configmap.yaml, secret.yaml, serviceaccount.yaml
    network/       networkpolicy.yaml
    _helpers.tpl
```

One chart, environment-differentiated by `-f values-{env}.yaml`
overlays (not yet written — `values.yaml`'s defaults are a reasonable
production starting point) per `DEVOPS.md` §2's Twelve-Factor config
parity rule.

**Deliberate deviation from `DEVOPS.md` §2's illustrative structure**:
that document sketches separate `ocr-worker`/`ingestion-worker`/
`memory-worker`/`eval-worker` Deployments with per-domain KEDA scalers.
This repository does not have separate worker processes for those
domains — every module's background task flows through one generic
Celery entrypoint (`app.infrastructure.queue.celery_task_runner.
run_registered_task`, RC-1 Phase 4 verified). The chart ships exactly
one `worker` Deployment, reflecting what actually exists, rather than
several empty Deployments with nothing distinct to route to them. If
per-domain worker pools are ever introduced in the application code,
the chart's `worker` template should be duplicated per pool at that
point, not before.

## Commands

```bash
helm lint charts/study-matrix
helm template study-matrix charts/study-matrix
helm template study-matrix charts/study-matrix \
  --set worker.keda.enabled=true \
  --set secrets.createLocalPlaceholder=true   # local validation only, see below

# Schema validation without a live cluster (kubeconform, not kubectl —
# `kubectl --dry-run=client --validate` requires a reachable API server
# even for client-side validation on recent kubectl versions)
kubeconform -strict -summary -kubernetes-version 1.31.0 <(helm template study-matrix charts/study-matrix)
```

## Secrets

**Never templated into this chart.** `values.yaml`'s `secretRefs`
section names five Kubernetes Secrets the chart expects a platform's
own secret-management pipeline (Vault, External Secrets Operator,
sealed-secrets, or a cloud provider's native secret-sync controller) to
create — matching `SECURITY.md` §3. `templates/config/secret.yaml`
exists only as a disabled-by-default (`secrets.createLocalPlaceholder:
false`) local-validation convenience — **never enable it against a real
cluster.**

Expected keys per secret (composed connection strings, not separate
host/user/password pieces — Kubernetes has no `$(VAR)` interpolation
across `envFrom` sources, only within a single container's own `env:`
list):

| Secret (`secretRefs.*`) | Keys |
|---|---|
| `databaseCredentials` | `DATABASE_URL` |
| `redisCredentials` | `REDIS_URL`, `CELERY_RESULT_BACKEND` |
| `celeryBroker` | `CELERY_BROKER_URL` |
| `jwtKeys` | `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY` |
| `llmProviderKeys` | `LLM_GATEWAY_OPENAI_API_KEY` / `LLM_GATEWAY_ANTHROPIC_API_KEY` / `LLM_GATEWAY_GEMINI_API_KEY` (only the providers actually configured) |

## Worker command (RC-1 Phase 4 verified — do not deviate)

```
celery -A app.infrastructure.queue.celery_task_runner worker --loglevel=info
```

**Not** `celery -A app.infrastructure.queue.celery_app worker` — that
module never imports `celery_task_runner`, so it registers zero tasks
(a real, reproducible gap between `celery_app.py`'s own docstring and
its actual behavior; see `docs/LOCAL_RUNBOOK.md` §9). The chart's
`worker` Deployment template hardcodes the correct command with an
inline comment explaining why, specifically so this doesn't regress.

Scheduler (Celery Beat) uses the *other* module on purpose:
```
celery -A app.infrastructure.queue.celery_app beat --loglevel=info
```
Beat only reads the `beat_schedule` dict defined directly on
`celery_app` and dispatches by task name — it never imports the task
function, so `celery_task_runner` is irrelevant to it.

## Operational gotcha found during RC-1 Phase 7/9 — model registration

`POST /api/v1/admin/models`'s `name` field is **cosmetic** (used only
for the platform's own model registry listing). **The literal string
sent to the LLM provider adapter is the model *version's*
`version_label`** (`GenerateCompletionUseCase`/
`StreamCompletionUseCase` pass `model=candidate.version_label`, not
`candidate.model.name`). Registering a model with `name: "qwen2.5:0.5b"`
but a version labeled `"v1"` produces a real `404 Not Found` from
Ollama's `/api/chat` at generation time, not at registration time — the
mismatch is silent until the first real call. When registering a model
version for the Ollama provider, **`version_label` must be the exact
Ollama model tag** (`ollama list`'s output), not an arbitrary semantic
version string.

## Embedding model version — no admin API exists yet

Unlike LLM Gateway models (`POST /api/v1/admin/models`) and prompt
templates (`POST /api/v1/admin/prompts`), there is currently **no REST
endpoint to create or activate an `EmbeddingVersion`**. It must be
seeded directly via `EmbeddingUnitOfWork`/`EmbeddingVersion` (see
`tests/integration/modules/embedding/test_embedding_repositories.py`
for the pattern RC-1 Phase 9 followed) — an operational gap worth
closing with a small admin endpoint in a future pass, not a release
blocker (the default `HashingEmbeddingProvider` needs no external
credentials and works correctly once a version row exists).

## Monitoring

```
monitoring/
  prometheus/
    scrape-config.yaml   # kubernetes_sd_configs-based, pod-label-driven
    alert-rules.yaml     # 7 rules, every metric name verified real
  grafana/
    dashboards/study-matrix-golden-signals.json
    provisioning/datasources/prometheus.yaml
    provisioning/dashboards/dashboards.yaml
```

Validate: `promtool check rules monitoring/prometheus/alert-rules.yaml`.
Every alert references a metric this repository's `app/core/metrics.py`
/ `app/modules/*/infrastructure/metrics.py` actually exports via the
real `GET /metrics` endpoint — none invented. Two of `DEVOPS.md` §5's
five named alert categories (DLQ queue depth, LLM-provider total-
outage) have no corresponding Prometheus metric yet and are documented
as gaps in the alert-rules file itself rather than faked with a metric
name that doesn't exist.
