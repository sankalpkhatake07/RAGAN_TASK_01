# Security Architecture
## Study Matrix — AI Doubt Solving Assistant

Version: 2.1.0 · Status: Milestone 2 — Identity & Access implemented
Supersedes: 2.0.0

---

## 0b. Implementation Status (Milestone 2)

§1 (JWT/Argon2id), §2 (RBAC), §4 (rate limiting), and §7 (audit logging) are now implemented as designed — RS256 access tokens, Argon2id password hashing, opaque rotated refresh tokens with reuse detection, and a full audit trail on every auth event. One correction surfaced during implementation: the shared exception hierarchy (`app/domain/exceptions.py`, Milestone 1) only had `AuthorizationError → 403`, with no distinct "not authenticated at all" case — an `AuthenticationError → 401` was added, and every Identity exception that means "no valid credential" (`InvalidCredentialsError`, `AccountLockedError`, `InvalidAccessTokenError`, `InvalidRefreshTokenError`, `RefreshTokenReuseDetectedError`) now extends it, while `InsufficientPermissionError`/`EmailNotVerifiedError` correctly remain `AuthorizationError` (403). MFA/TOTP and OAuth2 (§1's "future enhancement" items) remain unimplemented.

## 0. Changelog (v1.0.0 → v2.0.0)

| Fix | Change |
|-----|--------|
| Compliance gap | Added §12a (FERPA) and §12b (COPPA) — this is a student-facing product plausibly serving minors and institutional (school) customers, and GDPR/SOC2/ISO27001 alone did not cover that. |
| RAG security gap | Added §5a — poisoned-knowledge-base and retrieval-integrity threats, distinct from prompt injection. |
| OCR security gap | Added §5b — OCR output as a prompt-injection vector, explicitly cross-referenced to §5 rather than left implicit. |
| AI safety gap | Added §5c — age-appropriate content/safety classification, distinct from hallucination/grounding checks (which live in RAG_DESIGN.md). |
| Tenant isolation | Added §2a — authorization is now tenant-scoped in addition to RBAC/ABAC (DATABASE.md §0, API_SPEC.md §1a). |

## 1. Authentication

- **JWT** access tokens (short-lived, 15 min, RS256-signed) + opaque refresh tokens (long-lived, rotated on use, stored hashed in PostgreSQL/Redis).
- **OAuth2** (Authorization Code + PKCE) for Google and Microsoft SSO; local email/password as a fallback with bcrypt/argon2 hashing (argon2id preferred, work factor tuned to ≥ 250ms on production hardware).
- Refresh token rotation: each use issues a new refresh token and invalidates the prior one; reuse of a revoked token triggers full session family revocation (breach detection).
- MFA (TOTP) available as an opt-in for platform-admin and content-admin roles at minimum; recommended for all roles as a future enhancement.

## 2. Authorization: RBAC + ABAC

- **RBAC** roles: `student`, `guest`, `content_admin`, `platform_admin`, `support_agent`, `system_worker`. Each role maps to a fixed permission set enforced at the API layer via a dependency/decorator, never inside a route handler's business logic.
- **ABAC** layer on top of RBAC for resource-level checks that RBAC alone can't express: ownership (`user_id == resource.owner_id`), tenant scoping (multi-tenant institutional deployments), and read-only support-agent access (support role can `GET` a conversation but never `PUT`/`DELETE`).
- Authorization decisions are centralized in a single policy-evaluation service/module so rules are auditable and testable independent of route wiring.

## 2a. Tenant Isolation

- Every institutional deployment is a `tenant` (DATABASE.md §0/§2); authorization is a three-layer check — RBAC role, ABAC ownership, then tenant scope (API_SPEC.md §1a) — and all three must pass.
- Tenant isolation is enforced at three independent layers so a bug in any single layer doesn't produce a cross-tenant leak: (1) the API-layer policy check (§2), (2) the query layer — every repository method touching a tenant-scoped table takes `tenant_id` as a mandatory filter parameter, not an optional one, so it's a compile-time-visible omission to forget it (CODING_STANDARDS.md §14), and (3) the Qdrant payload filter (DATABASE.md §11) for vector search.
- A `super_admin` role (internal, platform-operator only — never assigned to a customer) is the sole exception permitted to act cross-tenant, and every such action is audit-logged with the target tenant explicit (API_SPEC.md §1a).
- Tenant data is logically isolated within shared infrastructure (shared PostgreSQL/Qdrant clusters with `tenant_id` filtering), not physically isolated per tenant, at the tiers currently in scope; a dedicated single-tenant deployment option is a valid future enhancement for institutional customers with stricter data-residency contracts but is not required for the v1 compliance bar (§12).

## 3. Transport & Secrets

- **HTTPS everywhere**: TLS 1.2+ enforced at the ingress/load balancer; internal service-to-service traffic within the cluster also TLS-encrypted (mTLS via service mesh where available).
- **Secrets Management**: all credentials (DB passwords, LLM API keys, OAuth client secrets, signing keys) stored in a managed secrets vault (e.g., HashiCorp Vault or cloud KMS-backed secret store) — never in source, container images, or environment files committed to version control. Application reads secrets at boot via short-lived vault tokens, not baked into images.
- **Key Rotation**: JWT signing keys and encryption keys rotated on a defined schedule (e.g., quarterly) with overlapping validity windows (`kid`-based key selection) so rotation is zero-downtime.

## 4. Rate Limiting & Edge Protection

- **Rate Limiting**: sliding-window limits enforced per user/tenant/IP tier at the API gateway (backed by Redis counters); tiered by plan (guest < free < paid < institutional).
- **WAF**: web application firewall in front of the ingress, filtering known attack signatures (SQLi, XSS payloads, path traversal) before traffic reaches application pods.
- Both layers return standardized `429`/`403` error envelopes (see API_SPEC.md) and never leak internal error detail to the client.

## 5. Input Validation & Injection Defense

- All request bodies validated against strict Pydantic schemas (extra fields rejected, types/ranges enforced) before reaching application logic.
- **SQL Injection Prevention**: exclusively parameterized queries via SQLAlchemy ORM/Core; no raw string-interpolated SQL permitted (enforced via lint rule, see CODING_STANDARDS.md).
- **XSS**: API is a JSON contract (not server-rendered HTML), so output encoding risk is limited to any admin web UI consuming this API — that UI is responsible for context-aware output encoding; the API itself never returns unescaped HTML.
- **CSRF**: not applicable to bearer-token JSON APIs consumed by non-browser-cookie clients; if a cookie-based session is ever introduced for a web client, CSRF tokens (double-submit cookie) become mandatory at that time.
- **Prompt Injection Prevention**: OCR output and user text are treated as untrusted data, never concatenated directly into system-level instructions. Retrieved RAG context and user input are placed in clearly delimited, labeled sections of the prompt; a pre-generation classifier/heuristic screens for known injection patterns ("ignore previous instructions", embedded role markers) and strips/flags them before the prompt reaches the LLM. The LLM Gateway enforces an allow-list of permitted "tool"/function-calling actions — no arbitrary tool execution derived from model output.

## 5a. RAG Security

Distinct from prompt injection (§5, which is about *runtime* untrusted input): RAG security is about the integrity of the *knowledge base itself*, since `content_admin` is a real role with ingestion rights and the retrieved content is later presented to students as a trusted citation.

- **Poisoned-document threat model**: a compromised or malicious content-admin account, or a bug in the ingestion pipeline, could introduce adversarial text into a document (e.g., text engineered to be retrieved and then act as an embedded instruction once it lands in the LLM prompt as "trusted" retrieved context). Mitigations: (1) the same prompt-injection screening applied to user input (§5) is also applied to *retrieved chunk content* immediately before it enters the prompt, not just at ingestion time, since ingestion-time-clean content plus a later injection into the vector store bypasses an ingestion-only check; (2) document ingestion requires `content_admin` role plus tenant scope (§2a) — a compromised student account cannot reach ingestion endpoints at all; (3) all ingestion/version/retire actions are audit-logged (DATABASE.md §7) with actor + diff, enabling forensic rollback to a prior document version.
- **Citation trust boundary**: because a citation is presented to the student as an authoritative source, retrieval results are never rendered as citations without passing through the `VERIFY`/grounding check (RAG_DESIGN.md §8) — a chunk that matched semantically but reads as an instruction rather than educational content is filtered before citation, not after.
- **Cross-tenant retrieval leakage**: prevented structurally, not just by policy, via the mandatory `tenant_id` payload filter on every Qdrant query (DATABASE.md §11-12) — a retrieval query has no code path that omits the filter.

## 5b. OCR Security

OCR output is user-controlled content by another name — a handwritten or printed image can be crafted to produce text that reads as a system instruction once extracted — so it is subject to **exactly the same prompt-injection defenses as free-typed user text** (§5), not a separate weaker path. Specifically: OCR output (`regions[].text`, OCR_DESIGN.md §8) is treated as untrusted, passes through the same pre-generation injection screen, and is placed in the same clearly delimited prompt section as user text before reaching the LLM Gateway. In addition, file-upload-specific controls apply before OCR ever runs (§6): MIME/magic-byte validation and malware scanning happen upstream of any OCR engine invocation.

## 5c. AI Safety Layer

Distinct from hallucination/grounding validation (RAG_DESIGN.md §8, which asks "is this answer supported by evidence"): the AI Safety Layer asks "is this content appropriate to show this audience," which matters specifically because Study Matrix's actors include students who may be minors (§12b).

- A content-safety classifier screens both the generated answer and any user-submitted free text (feedback comments, question text) for unsafe categories (self-harm, explicit content, harassment) before either is persisted or displayed — implemented as a distinct guardrail stage from the hallucination `VERIFY` node, since the two checks answer different questions and can fail independently.
- Full design (classifier choice, thresholds, escalation path for a flagged interaction, human-review queue for edge cases) is owned by `AI_PLATFORM.md` §Safety Validation; this section defines the *security requirement* (mandatory, cannot be disabled per-tenant) that document must satisfy.

## 6. File Upload Security

- Upload size and MIME-type allow-listed (`image/jpeg`, `image/png`, `image/heic`, `application/pdf`) and enforced both at the API layer and by re-validating actual file content (magic-byte sniffing), not just the declared `Content-Type`.
- **Virus/malware scanning** on every uploaded file (e.g., ClamAV or equivalent) before it is persisted to object storage or handed to the OCR pipeline; infected files are rejected and the attempt is audit-logged.
- Uploaded files are stored with randomized, non-guessable object keys and served only via short-lived signed URLs — never a publicly listable bucket path.

## 7. Audit Logging

- Every admin mutation, authentication event (login, failed login, token refresh, revocation), and data-subject action (export/delete request) writes an immutable row to `audit_logs` (actor, action, target, correlation ID, timestamp) — see DATABASE.md §7.
- Audit logs are write-once from the application role (no UPDATE/DELETE grant) and shipped to a separate, access-restricted log store for long-term retention independent of the primary database's operational retention window.

## 8. Encryption

- **At rest**: AES-256 encryption for PostgreSQL (transparent data encryption or disk-level encryption depending on hosting), Redis persistence snapshots, Qdrant storage volumes, and object storage buckets.
- **In transit**: TLS 1.2+ for all external and internal traffic (see §3).
- **Field-level**: highly sensitive fields (if any PII beyond account basics is ever stored) are additionally encrypted at the application layer with envelope encryption via the secrets vault/KMS, independent of storage-layer encryption.

## 9. Backup Security

- Backups (see DATABASE.md §19) are encrypted with the same key-management scheme as primary storage, access-restricted to a narrow operational role, and periodically test-restored to verify both integrity and that encryption/access controls hold on the restored copy.

## 10. Cloud Security

- Principle of least privilege for all service accounts/IAM roles; no service is granted broader cloud permissions than its function requires (e.g., the OCR worker cannot write to the billing/analytics store).
- Network segmentation: data-tier resources (PostgreSQL, Redis, Qdrant) are not directly reachable from outside the cluster/VPC; only application pods within the private network can reach them.
- Infrastructure-as-code (Helm/Terraform) reviewed the same as application code; no manual, undocumented production configuration changes.

## 11. OWASP Top 10 Alignment

| OWASP Risk | Mitigation |
|------------|------------|
| A01 Broken Access Control | RBAC + ABAC centralized policy layer (§2), ownership checks on every resource fetch |
| A02 Cryptographic Failures | TLS everywhere, AES-256 at rest, key rotation (§3, §8) |
| A03 Injection | Parameterized queries, strict schema validation, prompt-injection screening (§5) |
| A04 Insecure Design | Threat modeling per module during design review; guardrails baked into the AI pipeline (SRS.md Risk Analysis) |
| A05 Security Misconfiguration | IaC-reviewed infra, no default credentials, hardened container images, WAF (§4, §10) |
| A06 Vulnerable/Outdated Components | Automated dependency scanning in CI (see CODING_STANDARDS.md CI Requirements) |
| A07 Identification/Auth Failures | JWT + OAuth2, refresh rotation, MFA for privileged roles, breach-detection on token reuse (§1) |
| A08 Software/Data Integrity Failures | Signed webhook payloads, image supply-chain scanning, reproducible builds |
| A09 Logging/Monitoring Failures | Structured logs + audit logs + correlation IDs + alerting (see ARCHITECTURE.md observability) |
| A10 Server-Side Request Forgery | Outbound requests (e.g., webhook delivery, OAuth callbacks) validated against an allow-list; no user-controlled URL fetch on the server without validation |

## 12. Compliance

- **SOC 2**: control readiness across security, availability, and confidentiality trust criteria — access reviews, change management via PR + CI gates, incident response runbooks, vendor risk review for LLM/OCR providers.
- **ISO 27001**: information security management system practices — asset inventory (data classification for PII vs. educational content), risk assessment cadence, documented security policies.
- **GDPR**: lawful basis for processing documented; data subject rights implemented end-to-end — export (`GET` of all user data across PostgreSQL, memory, and conversation stores) and erasure (cascading delete/anonymization across relational data, Redis session state, and Qdrant memory vectors) triggered via the Memory/Admin APIs (see API_SPEC.md §8, §11); data processing agreements required for any sub-processor (LLM provider, cloud OCR vendor).

## 12a. FERPA (Family Educational Rights and Privacy Act)

Applicable because institutional (school/university) customers (SRS.md Actors — Content Admin, and the BG-5 institutional-sales goal) mean conversation transcripts, OCR'd homework, and performance-adjacent memory items constitute **education records** for students at those institutions, not just generic user data.

- A tenant (institution) is the FERPA-relevant data controller for its students' records; Study Matrix acts as a "school official"/service provider under a signed data-sharing agreement per tenant, consistent with the tenant model in DATABASE.md §0.
- Institutional admins (`content_admin`/`platform_admin` scoped to their tenant, API_SPEC.md §1a) can access their own students' conversation history read-only for legitimate educational oversight (mirrors the existing `support_agent` read-only pattern, §2), but never another tenant's data (tenant isolation, §2a).
- A parent/guardian or eligible student's right to inspect and request correction of education records is satisfied by the existing Memory/History export APIs (API_SPEC.md §8, §10); FERPA's "right to request amendment" additionally requires a documented dispute/correction workflow — added as an Admin API concern (`/admin/tenants/{id}/records/{id}/dispute`, tracked but not yet detailed at endpoint level pending institutional pilot scoping).
- Disclosure to any third party (including the LLM providers in the Multi-LLM Gateway) is limited to what's necessary to provide the service, consistent with FERPA's "school official" exception; this constrains what raw student content can ever leave the platform boundary and is enforced by the same untrusted-input handling already required for prompt-injection defense (§5) — the LLM provider only ever receives the minimum context needed to answer, never a full unredacted transcript export.

## 12b. COPPA (Children's Online Privacy Protection Act)

Applicable because "student" (SRS.md Actors) plausibly includes children under 13 in a K-12 deployment context, which COPPA (US) regulates regardless of institutional vs. direct-consumer signup.

- **Age gate**: direct-consumer registration (`POST /auth/register`, API_SPEC.md §2) requires an age/grade-level declaration at signup; accounts declaring under-13 age are only permitted through the institutional (tenant-sponsored) path with verifiable parental/school consent on file at the tenant level — direct self-service signup for a declared under-13 user is blocked, not merely discouraged.
- **Minimized data collection for minors**: for tenant-sponsored under-13 accounts, long-term memory extraction (MEMORY_ENGINE.md §6) is restricted to strictly academic facts (already the general policy, MEMORY_ENGINE.md §10) with no behavioral/advertising-adjacent inference of any kind, and analytics events (DATABASE.md §17) for these accounts are aggregated only, never joined back to an individually identifiable minor outside the tenant's own oversight views.
- **No third-party disclosure beyond service delivery**: identical constraint to FERPA §12a's "school official" limitation — for a COPPA-covered account, data sent to an LLM provider is scoped to the minimum needed per-request and is not usable by that provider for their own model training under the vendor's data processing agreement (§3 secrets/vendor management extends to this contractual requirement).
- **Parental/institutional access and deletion rights**: mirrors GDPR erasure (above) — a parent or the sponsoring institution can request full deletion of a minor's account and all associated data (conversations, memory, feedback) via the same Memory/Admin erasure path, with no retention exception beyond what's legally mandated (e.g., audit logs, §12a) even under the standard retention policy (DATABASE.md §21).

## 13. Disaster Recovery & Incident Response

- Incident response runbook defines severity tiers, on-call escalation, and a communication plan; security incidents (suspected breach, credential leak) trigger immediate key rotation and affected-session revocation.
- Disaster recovery (system-level RPO/RTO) is defined in DATABASE.md §20; security-specific incident postmortems feed back into this document and the risk register in SRS.md §11.
