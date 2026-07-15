"""Local-disk `ObjectStoragePort` adapter — the self-hosted-friendly
default (`ARCHITECTURE.md` §21, §23's cloud-agnostic-core rule).

"Signed URL" is a real contract here, not skipped because there's no
cloud SDK involved: a short-lived HMAC-signed token references the key,
resolved by `app.api.v1.files`'s dedicated route — so both this adapter
and `S3CompatibleStorageAdapter` honor the same "no direct, unsigned
access" requirement (`SECURITY.md` §6).
"""

import base64
import hashlib
import hmac
import time
from pathlib import Path

from app.domain.ports.object_storage_port import (
    ObjectNotFoundError,
    ObjectStoragePort,
    StoredObjectRef,
)


class LocalFileSystemStorageAdapter(ObjectStoragePort):
    def __init__(self, *, root_dir: str, base_url: str, signing_secret: str) -> None:
        self._root = Path(root_dir)
        self._base_url = base_url.rstrip("/")
        self._signing_secret = signing_secret.encode("utf-8")

    def _path_for(self, key: str) -> Path:
        # `key` is always a server-generated, non-user-controlled value
        # (UUID-based path segments) by the time it reaches this adapter —
        # still resolved and defensively checked to stay under `_root`,
        # since trusting that upstream invariant blindly here would make
        # this the one place a future caller's mistake becomes a path
        # traversal.
        resolved = (self._root / key).resolve()
        if not resolved.is_relative_to(self._root.resolve()):
            raise ValueError(f"Refusing to resolve object key outside storage root: {key!r}")
        return resolved

    async def upload(self, key: str, content: bytes, *, content_type: str) -> StoredObjectRef:
        path = self._path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return StoredObjectRef(key=key, size_bytes=len(content))

    async def download(self, key: str) -> bytes:
        path = self._path_for(key)
        if not path.is_file():
            raise ObjectNotFoundError(key)
        return path.read_bytes()

    async def generate_signed_url(self, key: str, *, expires_in_seconds: int) -> str:
        expires_at = int(time.time()) + expires_in_seconds
        payload = f"{key}:{expires_at}"
        signature = hmac.new(self._signing_secret, payload.encode("utf-8"), hashlib.sha256).digest()
        token = (
            base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")
            + "."
            + base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
        )
        return f"{self._base_url}/{token}"

    async def delete(self, key: str) -> None:
        path = self._path_for(key)
        path.unlink(missing_ok=True)

    async def exists(self, key: str) -> bool:
        return self._path_for(key).is_file()

    def verify_signed_token(self, token: str) -> str:
        """Validate a token minted by `generate_signed_url` and return its
        `key`. Raises `ValueError` if the signature is invalid or the
        token has expired. Used by `app.api.v1.files`'s serving route —
        the inverse operation of this adapter's own signing, kept in the
        same class so the signing scheme has exactly one implementation.
        """

        try:
            payload_b64, signature_b64 = token.split(".", 1)
            payload = base64.urlsafe_b64decode(payload_b64 + "==").decode("utf-8")
            signature = base64.urlsafe_b64decode(signature_b64 + "==")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Malformed signed URL token") from exc

        expected_signature = hmac.new(
            self._signing_secret, payload.encode("utf-8"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(signature, expected_signature):
            raise ValueError("Invalid signed URL token")

        key, _, expires_at_raw = payload.rpartition(":")
        if not key or int(expires_at_raw) < int(time.time()):
            raise ValueError("Signed URL token has expired")
        return key
