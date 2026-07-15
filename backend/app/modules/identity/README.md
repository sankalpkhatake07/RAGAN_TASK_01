# app/modules/identity

Identity & Access Management (Milestone 2) — the first business module, following `CODING_STANDARDS.md` §3's full `api/application/domain/infrastructure` layout.

| Path | Responsibility |
|---|---|
| `domain/` | `User`/`Role`/`Session`/`RefreshToken`/`EmailVerificationToken`/`PasswordResetToken` entities, `EmailAddress`/`PlaintextPassword` value objects, the exception hierarchy, and every port (`UserRepositoryPort`, `PasswordHasherPort`, `TokenSignerPort`, `EmailSenderPort`, `SessionRevocationCachePort`). Zero framework imports. `domain/services/permissions.py` is the single source of truth for role → permission resolution — the Alembic migration seeds from it directly rather than duplicating the data. `AuditLogEntry`/`AuditLogRepositoryPort` moved to `app.domain`/`app.domain.ports` in Milestone 3 — `audit_logs` is a platform-wide shared table (`DATABASE.md` §7), not an Identity-owned concept; `IdentityUnitOfWork.audit_logs` now returns the foundation-level `app.infrastructure.db.audit_log_repository.AuditLogRepository`, with identical behavior. |
| `application/use_cases/` | One use case per operation (`RegisterUserUseCase`, `LoginUseCase`, `RefreshTokenUseCase`, ...), grouped into a handful of files by bounded concern (auth, sessions, verification, password reset, roles, queries). Each owns exactly one `IdentityUnitOfWork` transaction and writes its audit trail inside it. |
| `infrastructure/` | `models.py` (SQLAlchemy ORM), `repositories.py` (implements every domain repository port), `password_hasher.py` (Argon2id), `token_signer.py` (RS256 JWT via PyJWT), `email_sender.py` (`LoggingEmailSender` — logs dispatch, does not deliver; see the top-level `README.md`'s Self-Review for why that's a deliberate scope boundary), `session_cache.py` (Redis revocation denylist), `opaque_tokens.py` (shared refresh/verification/reset token generation+hashing), `unit_of_work.py` (`IdentityUnitOfWork`, bundling six module-local repositories plus the foundation `AuditLogRepository` on one transaction). |
| `api/` | `router.py` (all `/auth/...` and `/admin/users/{id}/roles` routes), `schemas.py` (Pydantic request/response DTOs), `dependencies.py` (`get_current_principal`, `require_permission(...)`), `middleware.py` (`authentication_middleware` — resolves the principal from a Bearer token on every request; never itself rejects a request for lacking one, since many routes are public). |

## Why authorization isn't a blanket ASGI middleware

`authentication_middleware` resolves *who* is asking; it can't also decide *whether a given route requires that* without extra per-route metadata FastAPI's `BaseHTTPMiddleware` doesn't expose cheaply. `require_permission(...)`/`get_current_principal` (FastAPI `Depends`) are the framework-idiomatic equivalent of "authorization middleware" here — used explicitly per protected route, same as every other per-route concern in this codebase.

## Redis keys owned by this module

`auth:session:{session_id}:revoked` — the fast-path revocation denylist `authentication_middleware` checks on every authenticated request. PostgreSQL (`sessions.revoked_at`) remains the source of truth; see `docs/API_SPEC.md` §2b.
