# Software Requirements Specification
## Study Matrix — AI Doubt Solving Assistant (Backend Platform)

Document Type: IEEE 830-style Software Requirements Specification
Version: 1.1.0
Status: Milestone 0 — Architecture Corrections Applied

---

## 0. Changelog (v1.0.0 → v1.1.0)

| Fix | Change |
|-----|--------|
| Compliance gap | §22 now includes FERPA/COPPA alongside GDPR/SOC2/ISO27001 (full detail in SECURITY.md §12a/§12b) — material given BG-5's institutional/school customers and a student user base plausibly including minors. |
| Multi-tenancy under-specified | §7 System Constraints now states the tenant model explicitly; BG-5 was always about institutional sales but the requirement that this be modeled as first-class tenancy (not just "security and compliance") wasn't spelled out. |
| Latency budget under-specified | §9 now cross-references the per-stage Performance Budget in ARCHITECTURE.md §19, since the aggregate p95 numbers alone didn't previously constrain any individual pipeline stage. |
| Canonical flow ambiguity | §14 Detailed Functional Flow now states the flow is asynchronous end-to-end, matching ARCHITECTURE.md §7. |

---

## 1. Executive Summary

Study Matrix is an AI-powered doubt-solving platform for students. A student captures or uploads an image of a question (printed, handwritten, an equation, a diagram, or a table), and the system extracts the content via OCR, retrieves supporting knowledge via Retrieval-Augmented Generation (RAG), reasons over it with one or more Large Language Models (LLMs), and returns a cited, step-by-step answer — optionally with generated diagrams — while remembering context across the conversation and across sessions.

This document specifies the backend platform that powers that experience: OCR ingestion, RAG knowledge retrieval, multi-LLM orchestration, conversational memory, citation tracking, diagram generation, secure APIs, analytics, and monitoring, built to operate at enterprise scale.

## 2. Business Goals

| ID | Goal |
|----|------|
| BG-1 | Reduce time-to-answer for a student doubt to under 10 seconds end-to-end (p95). |
| BG-2 | Guarantee every generated answer is traceable to a citation (textbook, prior answer, or model disclosure when no source exists). |
| BG-3 | Support 1,000,000 registered users and 100,000 concurrent requests without service degradation. |
| BG-4 | Avoid single-vendor LLM lock-in; support hot-swapping model providers without client-visible contract changes. |
| BG-5 | Meet enterprise security and compliance bars (SOC2, ISO 27001, GDPR) to enable institutional (school/university) sales. |
| BG-6 | Provide operational visibility (analytics + monitoring) sufficient to detect degraded answer quality, not just system downtime. |

## 3. Actors

| Actor | Description |
|-------|-------------|
| Student (End User) | Authenticated user who submits doubts (image/text), receives answers, and maintains conversation history. |
| Guest User | Unauthenticated/rate-limited user with restricted access (trial mode). |
| Content Admin | Manages the knowledge base: uploads textbooks/notes, curates citations, retires stale content. |
| Platform Admin | Manages users, roles, quotas, system configuration, and views platform-wide analytics. |
| Support Agent | Read-only access to a user's conversation history and diagnostics to resolve support tickets. |
| System / Background Worker | Non-human actor: ingestion pipelines, embedding refresh jobs, memory compaction jobs, analytics rollups. |
| External LLM Provider | Third-party inference service (e.g., OpenAI, Anthropic, self-hosted model) consumed via the Multi-LLM Gateway. |

## 4. User Stories

- As a **student**, I want to photograph a handwritten physics problem so that I receive a step-by-step solution without typing it out.
- As a **student**, I want every answer to show which textbook or source it came from so that I can trust and verify it.
- As a **student**, I want the assistant to remember what we discussed earlier in the conversation (and across sessions) so I don't have to repeat context.
- As a **student**, I want a diagram generated when a concept is easier to understand visually (e.g., a free-body diagram or a flowchart).
- As a **content admin**, I want to upload new textbook PDFs so that the knowledge base stays current for the next academic term.
- As a **platform admin**, I want to see per-tenant usage and error-rate dashboards so I can catch quality regressions before students report them.
- As a **support agent**, I want to view (not edit) a specific user's recent sessions so I can diagnose a reported bad answer.
- As the **system**, I need to fail over from one LLM provider to another transparently so a provider outage does not cause a visible failure.

## 5. Functional Requirements

| ID | Requirement |
|----|-------------|
| FR-1 | The system shall accept image uploads (JPEG/PNG/HEIC/PDF page) and text input as a doubt submission. |
| FR-2 | The system shall run OCR on submitted images, supporting printed text, handwriting, mathematical notation, tables, and diagrams/flowcharts, returning extracted text with a confidence score and bounding boxes. |
| FR-3 | The system shall route OCR output (and/or raw text) through a RAG pipeline to retrieve relevant supporting passages from the knowledge base. |
| FR-4 | The system shall generate an answer using one of several configured LLM providers, selected by routing policy (cost, latency, capability, availability). |
| FR-5 | The system shall attach citations to every factual claim in an answer that was derived from retrieved context; answers with no retrieved support shall be explicitly labeled as model-generated without a source. |
| FR-6 | The system shall optionally generate a diagram (flowchart, graph, geometric figure) when the answer benefits from visual representation. |
| FR-7 | The system shall persist conversation turns as short-term (session) memory and selectively promote durable facts to long-term memory. |
| FR-8 | The system shall retrieve relevant long-term memory when responding, without exceeding the LLM context budget. |
| FR-9 | The system shall expose a conversation history API allowing a user to list, retrieve, and delete past sessions. |
| FR-10 | The system shall allow a user to submit feedback (thumbs up/down, free text) on a specific answer. |
| FR-11 | The system shall support authentication via email/password and OAuth2 (Google, Microsoft) and issue JWT access/refresh tokens. |
| FR-12 | The system shall enforce role-based (RBAC) and attribute-based (ABAC) authorization on every endpoint. |
| FR-13 | Content admins shall be able to ingest, version, and retire knowledge base documents through an admin API. |
| FR-14 | The system shall expose analytics APIs summarizing usage, answer quality signals, and cost per provider. |
| FR-15 | The system shall expose health and readiness endpoints for orchestration platforms (Kubernetes probes). |
| FR-16 | The system shall support webhooks for asynchronous events (e.g., ingestion completed, long-running OCR completed). |
| FR-17 | The system shall rate-limit requests per user/tenant/IP tier and reject excess requests with a standard error response. |
| FR-18 | The system shall log every request with a correlation ID for end-to-end tracing across services. |

## 6. Non-Functional Requirements

| Category | Requirement |
|----------|-------------|
| Performance | p95 end-to-end doubt-resolution latency ≤ 10s for text doubts, ≤ 15s for image doubts with OCR. |
| Scalability | Horizontally scalable to 1M registered users and 100k concurrent requests via stateless services and autoscaling. |
| Availability | 99.9% monthly uptime SLO for the API gateway and core answer path. |
| Consistency | Eventual consistency acceptable for analytics and embedding refresh; strong consistency required for auth and billing-adjacent data. |
| Security | All data encrypted in transit (TLS 1.2+) and at rest (AES-256); secrets never stored in code or images. |
| Observability | Every service emits structured logs, metrics, and traces correlated by a request ID. |
| Maintainability | Clean Architecture boundaries enforced; no business logic in API route handlers. |
| Portability | Fully containerized; no dependency on a single cloud provider's proprietary services in the core domain layer. |
| Compliance | GDPR data subject rights (export/delete) supported; SOC2/ISO27001 control readiness for audit. |
| Cost Efficiency | LLM routing shall prefer the lowest-cost provider that meets the requested capability/latency tier. |

## 7. System Constraints

- Must integrate with at least two independent LLM providers at GA to avoid single-vendor dependency (BG-4).
- Must run on Kubernetes; no assumption of a specific managed PaaS.
- OCR must support offline/self-hosted operation as a fallback tier (no hard dependency on a cloud OCR vendor for core functionality).
- Vector storage must support metadata filtering (per-subject, per-grade-level, per-tenant) at query time.
- All mutating admin operations must be audit-logged and attributable to an actor.
- Institutional customers (BG-5) are modeled as first-class tenants: every tenant-scoped record carries a `tenant_id` (DATABASE.md §0/§2), and authorization is tenant-scoped in addition to RBAC/ABAC (SECURITY.md §2a, API_SPEC.md §1a). Direct-consumer (non-institutional) students are represented as users with `tenant_id = null`, not as a separate data model.

## 8. Assumptions

- Students primarily submit content in a small set of initially-supported languages (English + one regional language at GA); broader language support is a future enhancement.
- The initial knowledge base is seeded from licensed/owned textbook content; third-party copyrighted ingestion requires a separate legal review process outside this system's scope.
- LLM providers are reachable over the public internet with standard API-key based auth; on-prem/air-gapped LLM deployment is out of scope for v1.

## 9. Performance Targets

| Metric | Target |
|--------|--------|
| Text-only doubt, p50 latency | ≤ 4s |
| Text-only doubt, p95 latency | ≤ 10s |
| Image doubt (OCR + RAG + LLM), p95 latency | ≤ 15s |
| OCR accuracy (printed text) | ≥ 98% character accuracy |
| OCR accuracy (handwriting) | ≥ 90% character accuracy |
| RAG retrieval recall@10 (internal eval set) | ≥ 92% |
| API availability | 99.9% monthly |
| Background ingestion throughput | ≥ 500 pages/minute per worker pool |

These are end-to-end aggregate targets; see ARCHITECTURE.md §19 (Performance Budget) for how each is broken down into a per-pipeline-stage allocation (OCR, retrieval, generation, citation) so no single stage can silently consume the entire budget.

## 10. Acceptance Criteria

- A student can submit an image of a handwritten question and receive a cited answer within the p95 latency target.
- Every answer that draws on retrieved content includes at least one citation with a source identifier resolvable to the original document/passage.
- A returning user's next session reflects durable facts (e.g., stated grade level, subject preference) from prior sessions without re-asking.
- Disabling or failing one configured LLM provider does not cause visible failure to the end user (automatic failover to a healthy provider).
- All admin mutation endpoints produce an audit log entry containing actor, action, target, and timestamp.
- Load testing demonstrates the core answer path sustains 100k concurrent requests within the defined latency SLOs.

## 11. Risk Analysis

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| LLM hallucination presented as fact | High | Medium | Mandatory citation requirement (FR-5), guardrails, RAG-grounded prompting, confidence disclosure. |
| OCR misreads handwriting, corrupting the question | High | Medium | Confidence scoring, user confirmation step for low-confidence extractions, multi-engine fallback. |
| Single LLM provider outage | High | Medium | Multi-provider gateway with health-based routing and automatic failover (FR-4). |
| Vector DB/knowledge base staleness | Medium | Medium | Scheduled embedding refresh jobs, document versioning, cache invalidation strategy. |
| Prompt injection via OCR'd or user text | High | Medium | Input sanitization, prompt-injection detection layer, tool/action allow-listing (see SECURITY.md). |
| Cost overrun from unbounded LLM usage | Medium | High | Per-tenant/user quotas, rate limiting, cost-aware routing, real-time cost analytics (FR-14, FR-17). |
| PII exposure in memory/logs | High | Low | PII redaction pipeline, encryption at rest, retention/expiration policy (see MEMORY_ENGINE.md, SECURITY.md). |
| Vendor lock-in on vector DB/cloud services | Medium | Low | Repository pattern abstracting storage; interfaces defined in the domain layer. |

## 12. Dependencies

- PostgreSQL (system of record), Redis (cache/session/queue broker), Qdrant (vector store).
- At least two LLM provider APIs (chat/completion + embeddings).
- OCR engines: PaddleOCR/EasyOCR (self-hosted), Tesseract (offline fallback), optional cloud OCR.
- Message broker for background workers (Redis Streams or RabbitMQ) and a task runner (Celery or equivalent).
- Identity provider integration for OAuth2 (Google, Microsoft).
- Observability stack: OpenTelemetry collector, Prometheus, Grafana, centralized log store.
- Container orchestration: Kubernetes, Helm, CI/CD pipeline (see ARCHITECTURE.md).

## 13. Future Enhancements

- Additional language support for OCR and answer generation.
- Real-time collaborative doubt-solving (multiple students, one session).
- Teacher/parent dashboards with progress analytics.
- On-device/offline OCR for low-connectivity regions.
- Fine-tuned, subject-specialized model routing.

## 14. Detailed Functional Flow

This flow is **asynchronous end-to-end from the client's perspective** (canonical decision, ARCHITECTURE.md §7): the client never holds a connection open for the full pipeline duration.

1. Client submits a doubt (image and/or text) to the API Gateway, authenticated via JWT (tenant-aware, §7 above); the API returns `202 Accepted` immediately with a `question_id`/`answer_id` and a stream URL (API_SPEC.md §4).
2. In the background job: if an image is present, the request is routed to the OCR pipeline; extraction results (text, confidence, bounding boxes) are attached to the doubt.
3. The Question Orchestration service assembles a retrieval query from OCR text + user text + active session memory.
4. The RAG pipeline retrieves candidate passages (hybrid dense + sparse search), re-ranks them, and compresses context to fit the model budget.
5. The Multi-LLM Gateway selects a provider per routing policy and streams a generated answer, grounded in the retrieved context and conversation memory, to the client via SSE (API_SPEC.md §4a) as it's produced.
6. The Citation service resolves retrieved passages and/or prior answers to citable sources and attaches them to the response.
7. If applicable, the Diagram service generates a visual asset (e.g., Mermaid/SVG) referenced by the answer.
8. The response is persisted to conversation history; durable facts are extracted asynchronously and written to long-term memory.
9. A final SSE event carries the completed answer, citations, and any diagram reference; clients that cannot hold an SSE connection instead poll `GET /questions/{id}` for the same terminal state (API_SPEC.md §4a). Analytics events are emitted for the interaction.

## 15. API Requirements

See `API_SPEC.md` for full endpoint-level detail. At minimum, the platform must expose API surfaces for: Authentication, OCR, Question/Answer, RAG/Knowledge, Diagram, Citation, Memory, Feedback, History, Admin, Analytics, Monitoring/Health, and Webhooks — versioned, documented via OpenAPI, and secured per `SECURITY.md`.

## 16. Security Requirements

See `SECURITY.md` for full detail. Summary obligations: JWT + OAuth2 authentication, RBAC/ABAC authorization, TLS everywhere, secrets in a managed vault, rate limiting and WAF at the edge, input validation and prompt-injection defenses, file upload scanning, full audit logging, encryption at rest with key rotation, and alignment with OWASP Top 10, SOC2, ISO 27001, and GDPR.

## 17. Deployment Requirements

- Containerized services deployed to Kubernetes with per-service Horizontal Pod Autoscalers.
- Blue/green or canary rollout strategy for zero-downtime deployment.
- CI/CD pipeline enforcing linting, type checks, unit/integration tests, and security scanning before deploy (see CODING_STANDARDS.md).
- Environment parity across dev/staging/production via twelve-factor configuration (env vars, no baked-in config).

## 18. Error Handling

- All API errors return a standard error envelope (see API_SPEC.md) with a machine-readable code, human-readable message, and correlation ID.
- Transient upstream failures (LLM provider, OCR engine, vector DB) trigger retry with exponential backoff and circuit breaking before surfacing a failure.
- Partial failures (e.g., diagram generation fails but the answer succeeds) degrade gracefully — the core answer is still returned.

## 19. Scalability

- Stateless API and worker processes behind a load balancer; all session state externalized to Redis/PostgreSQL.
- Read-heavy paths (knowledge retrieval) scaled independently from write-heavy paths (ingestion) via separate service boundaries.
- Vector search sharded/partitioned by subject/tenant where collection size demands it.

## 20. Availability

- Multi-replica deployment per service, spread across availability zones.
- Health/readiness probes gate traffic admission; failing instances are automatically removed from rotation.
- Graceful degradation paths defined per external dependency (see Risk Analysis and ARCHITECTURE.md).

## 21. Disaster Recovery

- Automated, encrypted backups for PostgreSQL and Qdrant with defined RPO ≤ 15 minutes and RTO ≤ 1 hour for core data.
- Cross-region backup replication for production tier.
- Documented, tested restore runbook (see DATABASE.md for backup/recovery detail).

## 22. Compliance

- GDPR: data subject access, export, and deletion supported end-to-end, including propagation to memory and vector stores.
- SOC2 / ISO 27001: control readiness for access management, change management, logging/monitoring, and incident response.
- **FERPA**: conversation transcripts and OCR'd homework for students at institutional (tenant) customers are treated as education records; full detail in SECURITY.md §12a.
- **COPPA**: the student user base plausibly includes children under 13; age-gated signup, minimized data collection, and no third-party data disclosure beyond service delivery for minors; full detail in SECURITY.md §12b.
- Data residency configurability for institutional customers where required.
