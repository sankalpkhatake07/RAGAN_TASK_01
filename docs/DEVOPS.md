# DevOps: CI/CD, Deployment, Autoscaling, and Monitoring
## Study Matrix — AI Doubt Solving Assistant

Version: 1.0.0 · Status: Milestone 0 — New document (Architecture Readiness Review, §9 "DevOps Review")

---

## 0. Why This Document Exists

CODING_STANDARDS.md §23 defined CI *stages* without naming the tool; ARCHITECTURE.md referenced Helm/Kubernetes without a chart layout or rollout strategy; autoscaling and monitoring were mentioned in multiple documents without one owning the concrete configuration. This document is the single owner of all DevOps mechanics; other documents link here.

## 1. GitHub Actions Workflow

CI tool: **GitHub Actions**, running the stages defined in CODING_STANDARDS.md §23. Illustrative pipeline structure (documentation, not application code):

```yaml
# .github/workflows/ci.yml (illustrative structure)
name: ci
on:
  pull_request:
  push:
    branches: [main]

jobs:
  lint:
    steps: [ruff check, ruff format --check]
  typecheck:
    needs: lint
    steps: [mypy --strict / pyright --strict on changed files]
  unit-tests:
    needs: typecheck
    steps: [pytest tests/unit --cov, enforce 85% threshold per CODING_STANDARDS.md §24]
  integration-tests:
    needs: typecheck
    services: [postgres, redis, qdrant]  # testcontainers-style ephemeral services
    steps: [pytest tests/integration]
  eval-gate:
    needs: [unit-tests, integration-tests]
    if: changed prompt templates or model routing config
    steps: [run AI_PLATFORM.md §3 evaluation gate against golden datasets; fail PR if below SRS.md §9 thresholds]
  security-scan:
    needs: [unit-tests, integration-tests]
    steps: [pip-audit, container image scan (Trivy or equivalent)]
  build:
    needs: [security-scan, eval-gate]
    steps: [build + push container image, tag = git SHA]
  deploy-staging:
    needs: build
    if: branch == main
    steps: [helm upgrade --install study-matrix ./charts/study-matrix -f values-staging.yaml]
```

- Any stage failure blocks merge; no `--no-verify`/skipped checks (CODING_STANDARDS.md §23).
- The `eval-gate` stage is the CI-side enforcement of `AI_PLATFORM.md` §3's promotion gate — a PR that changes a prompt template or default model routing cannot merge if it regresses a golden-dataset metric below the SRS.md §9 threshold.
- Production deploys are a separate, manually-triggered workflow (`deploy-production.yml`) requiring an approved staging soak period, not an automatic push-to-main deploy.

## 2. Helm Chart Structure

```
charts/study-matrix/
  Chart.yaml
  values.yaml                 # defaults
  values-staging.yaml
  values-production.yaml
  templates/
    api/
      deployment.yaml
      hpa.yaml
      service.yaml
    workers/
      ocr-worker-deployment.yaml
      ingestion-worker-deployment.yaml
      memory-worker-deployment.yaml
      eval-worker-deployment.yaml
      keda-scaledobject.yaml   # queue-depth scalers, one per worker pool
    scheduler/
      cronjobs.yaml            # partition rotation, memory sweep, materialized view refresh, retention purge
    ingress/
      ingress.yaml             # SSE-aware: buffering disabled, extended idle timeout on /stream routes
    config/
      configmap.yaml
      secretproviderclass.yaml # Vault/KMS-backed secret injection, never plaintext values.yaml secrets
    dependencies/
      postgres-connection.yaml # points at managed instance or in-cluster operator, per environment
      redis-connection.yaml
      qdrant-connection.yaml
```

- One chart, environment-differentiated by `values-{env}.yaml` overlays — not separate charts per environment (Twelve-Factor config parity, SRS.md §17).
- Secrets are never templated directly into `values.yaml`; the chart references a `SecretProviderClass` (or equivalent) that pulls from the secrets vault at pod startup (SECURITY.md §3).

## 3. Kubernetes Deployment Strategy

- **Rollout strategy**: rolling update with `maxSurge: 25%` / `maxUnavailable: 0` for API pods (zero-downtime, SRS.md §17); worker pools tolerate brief unavailability (`maxUnavailable: 25%`) since jobs are queued and idempotent (ARCHITECTURE.md §13).
- **Canary promotion**: a new API/worker image version first receives a small traffic percentage (via ingress traffic-splitting or a canary Deployment scaled to ~5% of replicas) before full rollout; this is the *infrastructure*-level canary and is independent of the *model/prompt*-level canary in `AI_PLATFORM.md` §1/§2 — a code deploy and a model promotion are different axes of change and are rolled out independently.
- **Readiness gating**: `/health/ready` (API_SPEC.md §12) must pass (checks DB/Redis/Qdrant connectivity) before a pod receives traffic; a pod failing readiness is removed from rotation, never sent live traffic "optimistically."
- **Namespace split**: `ns-core` (API/worker/scheduler pods) and `ns-data` (stateful stores, where used in-cluster) per ARCHITECTURE.md §23, with NetworkPolicies restricting `ns-data` ingress to `ns-core` only (SECURITY.md §10).

## 4. Autoscaling Strategy

| Workload | Scaler | Metric |
|----------|--------|--------|
| API pods | Kubernetes HPA | CPU + request latency (custom metric via Prometheus adapter) |
| `ocr-workers`, `ingestion-workers`, `memory-workers`, `eval-workers` | **KEDA** ScaledObject | Redis Streams / RabbitMQ queue depth (direct, not proxied through generic CPU metrics) |
| GPU-backed OCR/embedding inference pods | KEDA + node-pool-level cluster autoscaler | Queue depth (KEDA) drives pod count; cluster autoscaler provisions/deprovisions GPU nodes to match |
| Scheduler (CronJobs) | N/A — fixed schedule, not autoscaled | N/A |

- KEDA is used specifically for queue-depth-driven worker pools rather than raw HPA custom metrics (ARCHITECTURE.md §18/§24 rationale) because it reacts faster and more precisely to backlog growth than a CPU-derived proxy metric.
- Scale-to-zero is enabled for `eval-workers` (bursty, schedule-driven load per `AI_PLATFORM.md` §3) but not for request-serving API pods (a minimum replica count is always maintained to avoid cold-start latency on the user-facing path).

## 5. Monitoring Architecture

```mermaid
flowchart LR
    APP[API / Worker Pods] -->|structured logs| LOGCOL[Log Collector]
    APP -->|metrics| PROM[Prometheus]
    APP -->|traces| OTEL[OTel Collector]
    LOGCOL --> LOGSTORE[(Centralized Log Store)]
    PROM --> GRAF[Grafana Dashboards]
    OTEL --> TRACESTORE[(Trace Store)]
    TRACESTORE --> GRAF
    PROM --> ALERT[Alertmanager]
    ALERT --> ONCALL[On-call Paging]
```

- **Logging**: structured JSON (CODING_STANDARDS.md §6), correlation-ID-tagged (API_SPEC.md §16), shipped to a centralized store independent of pod lifecycle.
- **Metrics**: Prometheus scrapes per-service metrics, including the per-stage latency histograms that back the `ARCHITECTURE.md` §19 Performance Budget — each pipeline stage (OCR, retrieval, generation, citation) emits its own duration histogram, not just an aggregate request duration, so a budget breach is attributable to a specific stage.
- **Tracing**: OpenTelemetry, trace ID correlated with `X-Correlation-Id` (API_SPEC.md §16) end-to-end across the async job lifecycle (§7 in ARCHITECTURE.md) — a single trace spans the initial `202` response, the background job execution, and the SSE stream emission, not just the initial HTTP request.
- **Alerting rules** (Alertmanager), tied directly to documents elsewhere in this set rather than invented ad hoc:
  - Per-stage latency budget breach (ARCHITECTURE.md §19) sustained over N minutes.
  - DLQ depth > 0 for any queue (ARCHITECTURE.md §13).
  - `AI_PLATFORM.md` §3 evaluation run failure (scheduled regression run).
  - Provider health (`provider:health:{provider}`, DATABASE.md §10) marking all configured LLM providers unhealthy simultaneously (total-outage condition).
  - Safety-queue backlog (`AI_PLATFORM.md` §6) growing unbounded (signals the classifier threshold or the moderation team's throughput needs review).
- **Dashboards**: Grafana, organized per module boundary (ARCHITECTURE.md §3) so each owning team has a dedicated view, plus one cross-cutting "Golden Signals" dashboard (latency, traffic, errors, saturation) for the on-call rotation.
