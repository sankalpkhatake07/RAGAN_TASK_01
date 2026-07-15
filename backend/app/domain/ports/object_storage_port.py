"""Object storage port.

Per `ARCHITECTURE.md` §21, raw uploads/generated artifacts are never
persisted directly by application code — they go through this port,
implemented by a self-hosted-friendly local adapter and an S3-compatible
adapter (AWS S3, MinIO, R2, ...), swappable behind `Settings.
object_storage_backend` (CODING_STANDARDS.md §4a-style port injection).
First implemented in Milestone 4 (OCR) since it's the first module that
needs to persist a raw upload; a future Knowledge Base/Diagram module
depends on the same port rather than each inventing its own.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StoredObjectRef:
    """A reference to a persisted object — enough to look it up again or
    generate a fresh signed URL, without exposing the raw storage key
    format to callers beyond what they stored it as."""

    key: str
    size_bytes: int


class ObjectStoragePort(ABC):
    """Persists and retrieves binary content by key.

    Every key follows the `ARCHITECTURE.md` §21 convention
    (`{prefix}/{tenant_id|"shared"}/{owner_id}/...`) — this port itself is
    prefix-agnostic; callers decide the key shape.
    """

    @abstractmethod
    async def upload(self, key: str, content: bytes, *, content_type: str) -> StoredObjectRef:
        """Persist `content` under `key`, overwriting any existing object
        at that key. Returns a reference including the persisted size."""

    @abstractmethod
    async def download(self, key: str) -> bytes:
        """Return the full content stored at `key`.

        Raises `ObjectNotFoundError` if no object exists at `key`.
        """

    @abstractmethod
    async def generate_signed_url(self, key: str, *, expires_in_seconds: int) -> str:
        """Return a short-lived URL granting time-limited read access to
        `key`, per `SECURITY.md` §6 — no adapter ever exposes a
        permanently-public or directly-listable path."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Remove the object at `key`. A no-op if it doesn't exist."""

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Return whether an object is currently stored at `key`."""


class ObjectNotFoundError(Exception):
    """Raised by `ObjectStoragePort.download` when `key` doesn't exist.

    A plain `Exception`, not a `DomainError` subclass — this is an
    infrastructure-layer signal. Application code that could genuinely
    encounter this on a user-facing path is expected to catch it and
    re-raise as the appropriate module-specific `DomainError` (e.g. a
    future `OCRSourceFileMissingError`).
    """
