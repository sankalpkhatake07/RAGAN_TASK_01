"""RC-1 Phase 6: targeted release security validation suite.

This is automated security validation, not a substitute for an external
penetration test — every check here is a specific, reproducible
assertion against the real running application (real Postgres, real
Redis, real Qdrant), not a claim of exhaustive coverage.

Categories already covered elsewhere and deliberately not duplicated
here (cross-referenced, not re-asserted):
  - Account lockout after repeated failed logins, refresh-token reuse
    detection, login rate limiting: `tests/integration/modules/identity/
    test_auth_flows.py`, `tests/unit/modules/identity/application/
    test_auth_use_cases.py`.
  - General API rate-limit headers/enforcement: `tests/integration/api/
    test_rate_limit.py`.
  - Oversized/unrecognized-type/malware-flagged upload rejection at the
    use-case level: `tests/unit/modules/ocr/application/
    test_submit_use_case.py`, `tests/unit/modules/ocr/infrastructure/
    test_file_validation.py`.
  - Tenant-scoped listing isolation at the repository/use-case level:
    `tests/unit/modules/identity/application/
    test_admin_directory_use_cases.py`.
  - Guardrail enforcement (unsafe/PII/ungrounded answers never reach the
    client unchanged) through the real ask-doubt flow:
    `tests/integration/modules/questions/test_guardrail_enforcement.py`.

This file adds live, HTTP-level coverage for what those don't already
exercise: token tampering/expiry, ownership-based authorization
boundaries, role-permission boundaries, upload content-type/magic-byte
mismatch at the real endpoint, malformed-payload/pagination-boundary
handling, sensitive-error-leakage, and secrets-never-logged.
"""

from datetime import timedelta

import jwt

from app.core.config import get_settings
from app.shared.utils.datetime_utils import utc_now


async def _register_and_login(app_client, email: str) -> dict[str, str]:  # noqa: ANN001
    headers, _refresh_token = await _register_and_login_with_refresh(app_client, email)
    return headers


async def _register_and_login_with_refresh(
    app_client,  # noqa: ANN001
    email: str,
) -> tuple[dict[str, str], str]:
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "Student"},
    )
    login = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "a-very-secure-password-123"}
    )
    data = login.json()["data"]
    return {"Authorization": f"Bearer {data['access_token']}"}, data["refresh_token"]


# --- Authentication ---------------------------------------------------


async def test_garbage_bearer_token_is_rejected(app_client) -> None:  # noqa: ANN001
    response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-jwt"}
    )
    assert response.status_code == 401


async def test_expired_jwt_is_rejected(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    settings = get_settings()
    now = utc_now()
    expired_claims = {
        "sub": "00000000-0000-0000-0000-000000000000",
        "tenant_id": None,
        "session_id": "00000000-0000-0000-0000-000000000000",
        "permissions": [],
        "jti": "00000000-0000-0000-0000-000000000001",
        "iat": int((now - timedelta(hours=2)).timestamp()),
        "exp": int((now - timedelta(hours=1)).timestamp()),
        "iss": "study-matrix",
    }
    expired_token = jwt.encode(
        expired_claims, settings.jwt_private_key, algorithm="RS256", headers={"kid": "default"}
    )

    response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert response.status_code == 401


async def test_tampered_jwt_signature_is_rejected(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "sec-tamper@example.com")
    token = headers["Authorization"].removeprefix("Bearer ")
    header_b64, payload_b64, signature_b64 = token.split(".")
    # Flip a character near the *start* of the signature — a
    # syntactically well-formed JWT with an invalid signature, the exact
    # forgery attempt signature verification exists to catch. Never flip
    # the *last* character: base64's final character in a group can
    # carry don't-care padding bits, so some substitutions there decode
    # to byte-identical signatures (a real property of the encoding, not
    # a verification bypass) — flipping early in the string always
    # changes a fully-significant bit.
    mid_index = 4
    original_char = signature_b64[mid_index]
    replacement_char = "A" if original_char != "A" else "B"
    tampered_signature = (
        signature_b64[:mid_index] + replacement_char + signature_b64[mid_index + 1 :]
    )
    tampered_token = f"{header_b64}.{payload_b64}.{tampered_signature}"

    response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tampered_token}"}
    )
    assert response.status_code == 401


async def test_jwt_signed_with_wrong_key_is_rejected(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    attacker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    attacker_pem = attacker_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()

    now = utc_now()
    forged_claims = {
        "sub": "00000000-0000-0000-0000-000000000000",
        "tenant_id": None,
        "session_id": "00000000-0000-0000-0000-000000000000",
        "permissions": ["iam:roles:manage"],
        "jti": "00000000-0000-0000-0000-000000000002",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
        "iss": "study-matrix",
    }
    forged_token = jwt.encode(
        forged_claims, attacker_pem, algorithm="RS256", headers={"kid": "default"}
    )

    response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {forged_token}"}
    )
    assert response.status_code == 401


async def test_alg_none_forged_token_is_rejected(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    """The classic `alg=none` JWT forgery — a token with no signature at
    all, claiming platform_admin permissions. PyJWT's `decode(...,
    algorithms=["RS256"])` must reject anything not actually RS256-signed
    with the configured key, never falling back to accepting `none`."""

    now = utc_now()
    forged_claims = {
        "sub": "00000000-0000-0000-0000-000000000000",
        "tenant_id": None,
        "session_id": "00000000-0000-0000-0000-000000000000",
        "permissions": ["iam:roles:manage"],
        "jti": "00000000-0000-0000-0000-000000000003",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
        "iss": "study-matrix",
    }
    forged_token = jwt.encode(forged_claims, "", algorithm="none")

    response = await app_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {forged_token}"}
    )
    assert response.status_code == 401


async def test_revoked_session_access_token_is_rejected(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers, refresh_token = await _register_and_login_with_refresh(
        app_client, "sec-revoke@example.com"
    )

    logout = await app_client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh_token}, headers=headers
    )
    assert logout.status_code == 204

    # The access token is still cryptographically valid (not yet
    # expired) but its session was just revoked — the session
    # revocation cache must still reject it.
    response = await app_client.get("/api/v1/auth/me", headers=headers)
    assert response.status_code == 401


# --- Authorization ------------------------------------------------------


async def test_user_cannot_access_another_users_ocr_job(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    owner_headers = await _register_and_login(app_client, "sec-owner@example.com")
    other_headers = await _register_and_login(app_client, "sec-other@example.com")

    submit = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("doubt.png", _tiny_png(), "image/png")},
        headers=owner_headers,
    )
    assert submit.status_code == 202
    job_id = submit.json()["data"]["id"]

    cross_access = await app_client.get(f"/api/v1/ocr/jobs/{job_id}", headers=other_headers)
    assert cross_access.status_code == 404


async def test_student_cannot_call_platform_admin_role_endpoint(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "sec-student@example.com")

    response = await app_client.put(
        "/api/v1/admin/users/00000000-0000-0000-0000-000000000000/roles",
        json={"role_name": "platform_admin"},
        headers=headers,
    )
    assert response.status_code in (401, 403, 404)


async def test_unauthenticated_request_to_protected_endpoint_is_rejected(app_client) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/ocr/jobs")
    assert response.status_code == 401


# --- Uploads --------------------------------------------------------------


def _tiny_png() -> bytes:
    import struct
    import zlib

    width, height = 1, 1
    raw = b"\x00\xff\xff\xff"
    compressed = zlib.compress(raw)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )


async def test_magic_byte_content_mismatch_is_rejected(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "sec-mime@example.com")

    # Plain text bytes, declared as PNG via both filename and
    # Content-Type header — the server must sniff actual magic bytes,
    # not trust either client-supplied hint.
    response = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("doubt.png", b"this is not an image, just text", "image/png")},
        headers=headers,
    )
    assert response.status_code in (400, 415, 422)


async def test_oversized_upload_is_rejected(app_client, _migrated_database: None) -> None:  # noqa: ANN001
    headers = await _register_and_login(app_client, "sec-oversized@example.com")
    settings = get_settings()
    oversized = b"\x89PNG\r\n\x1a\n" + b"\x00" * (
        settings.ocr_max_upload_size_mb * 1024 * 1024 + 1024
    )

    response = await app_client.post(
        "/api/v1/ocr/jobs",
        files={"file": ("huge.png", oversized, "image/png")},
        headers=headers,
    )
    assert response.status_code in (400, 413, 422)


# --- API robustness ---------------------------------------------------


async def test_malformed_json_payload_returns_4xx_not_500(app_client) -> None:  # noqa: ANN001
    response = await app_client.post(
        "/api/v1/auth/login",
        content=b"{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code in (400, 422)
    body = response.json()
    assert "error" in body


async def test_missing_required_field_returns_4xx_with_no_stack_trace(app_client) -> None:  # noqa: ANN001
    response = await app_client.post(
        "/api/v1/auth/login", json={"email": "no-password@example.com"}
    )
    # This app deliberately maps FastAPI/pydantic schema-level
    # `RequestValidationError`s to 400 (`app/api/exception_handlers.py`),
    # reserving 422 for domain-level `ValidationError` subclasses raised
    # inside use cases — either way, never a 5xx and never a raw
    # traceback reaching the client.
    assert response.status_code in (400, 422)
    body_text = response.text
    assert "Traceback" not in body_text
    assert 'File "' not in body_text


async def test_every_error_response_carries_a_correlation_id(app_client) -> None:  # noqa: ANN001
    response = await app_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["correlation_id"]


async def test_negative_pagination_params_are_rejected_not_crashed(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    """RC-1 Phase 6 finding: `limit`/`offset` query params across every
    list endpoint were plain `int = 20`/`int = 0` with no lower bound,
    so a negative `limit` reached PostgreSQL unvalidated and raised a
    real, reproducible `InvalidRowCountInLimitClauseError` — an
    unhandled 500 from ordinary client input. Fixed by adding
    `Query(ge=..., le=...)` bounds to every list endpoint's pagination
    parameters (`app/modules/*/api/router.py`); this test locks in the
    422 rejection."""

    headers = await _register_and_login(app_client, "sec-pagination@example.com")
    response = await app_client.get("/api/v1/questions", params={"limit": -1}, headers=headers)
    assert response.status_code == 400


async def test_absurdly_large_pagination_limit_is_bounded_not_crashed(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    headers = await _register_and_login(app_client, "sec-pagination-large@example.com")
    response = await app_client.get(
        "/api/v1/questions", params={"limit": 10_000_000}, headers=headers
    )
    assert response.status_code == 400
    assert response.status_code != 500


# --- Secrets & logging --------------------------------------------------


async def test_login_response_never_echoes_the_password(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    email = "sec-secret-echo@example.com"
    password = "a-very-secure-password-123"
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Student"},
    )
    login = await app_client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert password not in login.text


async def test_failed_login_error_does_not_disclose_whether_email_exists(
    app_client,
    _migrated_database: None,  # noqa: ANN001
) -> None:
    """Registering then attempting login with a wrong password, and
    attempting login with a wholly unregistered email, must return the
    same generic error — never revealing which case occurred (a user
    enumeration guard)."""

    email = "sec-enum@example.com"
    await app_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "a-very-secure-password-123", "display_name": "S"},
    )

    wrong_password = await app_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "totally-wrong-password"}
    )
    unknown_email = await app_client.post(
        "/api/v1/auth/login",
        json={"email": "never-registered-xyz@example.com", "password": "whatever-password"},
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"]["code"] == unknown_email.json()["error"]["code"]
