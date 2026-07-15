"""Unit tests for `PyJwtRs256TokenSigner`. Pure crypto — no external dependency."""

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import jwt
import pytest

from app.modules.identity.domain.exceptions import InvalidAccessTokenError
from app.modules.identity.infrastructure.token_signer import PyJwtRs256TokenSigner

_FIXTURES_DIR = Path(__file__).parents[4] / "fixtures"


@pytest.fixture
def signer() -> PyJwtRs256TokenSigner:
    return PyJwtRs256TokenSigner(
        private_key=(_FIXTURES_DIR / "test_private_key.pem").read_text(),
        public_key=(_FIXTURES_DIR / "test_public_key.pem").read_text(),
        key_id="test-key",
        issuer="study-matrix-test",
    )


def test_issued_token_verifies_successfully(signer: PyJwtRs256TokenSigner) -> None:
    user_id, session_id = uuid4(), uuid4()
    token = signer.issue_access_token(
        user_id=user_id,
        tenant_id=None,
        session_id=session_id,
        permissions=frozenset({"iam:roles:manage"}),
        ttl=timedelta(minutes=15),
    )

    claims = signer.verify_access_token(token)

    assert claims.user_id == user_id
    assert claims.session_id == session_id
    assert claims.tenant_id is None
    assert claims.permissions == frozenset({"iam:roles:manage"})


def test_token_header_carries_configured_key_id(signer: PyJwtRs256TokenSigner) -> None:
    token = signer.issue_access_token(
        user_id=uuid4(),
        tenant_id=None,
        session_id=uuid4(),
        permissions=frozenset(),
        ttl=timedelta(minutes=15),
    )
    header = jwt.get_unverified_header(token)
    assert header["kid"] == "test-key"
    assert header["alg"] == "RS256"


def test_expired_token_is_rejected(signer: PyJwtRs256TokenSigner) -> None:
    token = signer.issue_access_token(
        user_id=uuid4(),
        tenant_id=None,
        session_id=uuid4(),
        permissions=frozenset(),
        ttl=timedelta(seconds=-1),
    )
    with pytest.raises(InvalidAccessTokenError):
        signer.verify_access_token(token)


def test_tampered_token_is_rejected(signer: PyJwtRs256TokenSigner) -> None:
    token = signer.issue_access_token(
        user_id=uuid4(),
        tenant_id=None,
        session_id=uuid4(),
        permissions=frozenset(),
        ttl=timedelta(minutes=15),
    )
    # Flip a character in the middle of the payload segment specifically
    # (not the last character of the whole token, which — depending on
    # which base64url bit position it lands on — can decode to the same
    # underlying byte and produce a false-negative "still valid" test).
    header, payload, signature = token.split(".")
    mid = len(payload) // 2
    tampered_char = "A" if payload[mid] != "A" else "B"
    tampered_payload = payload[:mid] + tampered_char + payload[mid + 1 :]
    tampered = f"{header}.{tampered_payload}.{signature}"

    with pytest.raises(InvalidAccessTokenError):
        signer.verify_access_token(tampered)


def test_token_signed_with_a_different_key_is_rejected(
    signer: PyJwtRs256TokenSigner,
) -> None:
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as tmp_dir:
        other_private = Path(tmp_dir) / "other_private.pem"
        other_public = Path(tmp_dir) / "other_public.pem"
        subprocess.run(
            ["openssl", "genrsa", "-out", str(other_private), "2048"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["openssl", "rsa", "-in", str(other_private), "-pubout", "-out", str(other_public)],
            check=True,
            capture_output=True,
        )
        other_signer = PyJwtRs256TokenSigner(
            private_key=other_private.read_text(),
            public_key=other_public.read_text(),
            key_id="other-key",
            issuer="study-matrix-test",
        )
        token = other_signer.issue_access_token(
            user_id=uuid4(),
            tenant_id=None,
            session_id=uuid4(),
            permissions=frozenset(),
            ttl=timedelta(minutes=15),
        )
        with pytest.raises(InvalidAccessTokenError):
            signer.verify_access_token(token)


def test_wrong_issuer_is_rejected(signer: PyJwtRs256TokenSigner) -> None:
    other_issuer_signer = PyJwtRs256TokenSigner(
        private_key=(_FIXTURES_DIR / "test_private_key.pem").read_text(),
        public_key=(_FIXTURES_DIR / "test_public_key.pem").read_text(),
        key_id="test-key",
        issuer="a-different-issuer",
    )
    token = other_issuer_signer.issue_access_token(
        user_id=uuid4(),
        tenant_id=None,
        session_id=uuid4(),
        permissions=frozenset(),
        ttl=timedelta(minutes=15),
    )
    with pytest.raises(InvalidAccessTokenError):
        signer.verify_access_token(token)


def test_decode_unverified_for_logging_does_not_raise_on_garbage(
    signer: PyJwtRs256TokenSigner,
) -> None:
    assert signer.decode_unverified_for_logging("not-a-jwt") == {}
