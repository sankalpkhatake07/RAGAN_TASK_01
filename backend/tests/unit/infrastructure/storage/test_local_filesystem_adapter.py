"""Unit tests for `LocalFileSystemStorageAdapter` — real filesystem I/O
against a temp directory, no mocking (CODING_STANDARDS.md §8)."""

import pytest

from app.domain.ports.object_storage_port import ObjectNotFoundError
from app.infrastructure.storage.local_filesystem_adapter import LocalFileSystemStorageAdapter


@pytest.fixture
def adapter(tmp_path) -> LocalFileSystemStorageAdapter:  # noqa: ANN001
    return LocalFileSystemStorageAdapter(
        root_dir=str(tmp_path), base_url="/api/v1/files", signing_secret="test-secret"
    )


async def test_upload_then_download_round_trips_content(
    adapter: LocalFileSystemStorageAdapter,
) -> None:
    ref = await adapter.upload("a/b/c.png", b"hello world", content_type="image/png")
    assert ref.key == "a/b/c.png"
    assert ref.size_bytes == 11

    downloaded = await adapter.download("a/b/c.png")
    assert downloaded == b"hello world"


async def test_download_raises_for_missing_key(adapter: LocalFileSystemStorageAdapter) -> None:
    with pytest.raises(ObjectNotFoundError):
        await adapter.download("does/not/exist.png")


async def test_exists_reflects_upload_and_delete(adapter: LocalFileSystemStorageAdapter) -> None:
    assert await adapter.exists("x.png") is False
    await adapter.upload("x.png", b"data", content_type="image/png")
    assert await adapter.exists("x.png") is True
    await adapter.delete("x.png")
    assert await adapter.exists("x.png") is False


async def test_delete_is_a_noop_for_missing_key(adapter: LocalFileSystemStorageAdapter) -> None:
    await adapter.delete("never-existed.png")  # must not raise


async def test_signed_url_round_trips_to_the_same_key(
    adapter: LocalFileSystemStorageAdapter,
) -> None:
    url = await adapter.generate_signed_url("secret/doc.pdf", expires_in_seconds=60)
    token = url.rsplit("/", 1)[-1]
    assert adapter.verify_signed_token(token) == "secret/doc.pdf"


async def test_verify_signed_token_rejects_tampered_signature(
    adapter: LocalFileSystemStorageAdapter,
) -> None:
    url = await adapter.generate_signed_url("secret/doc.pdf", expires_in_seconds=60)
    token = url.rsplit("/", 1)[-1]
    payload_part, _, signature_part = token.rpartition(".")
    # Tamper a *middle* character, not the last one or two — trailing
    # base64 characters can encode overlapping/redundant bits (the same
    # class of flakiness as tampering the last character of a JWT), so a
    # middle-character swap is the only way to reliably guarantee the
    # decoded signature bytes actually change.
    midpoint = len(signature_part) // 2
    swapped_char = "a" if signature_part[midpoint] != "a" else "b"
    tampered_signature = signature_part[:midpoint] + swapped_char + signature_part[midpoint + 1 :]
    tampered = f"{payload_part}.{tampered_signature}"
    with pytest.raises(ValueError, match="Invalid signed URL token"):
        adapter.verify_signed_token(tampered)


async def test_verify_signed_token_rejects_expired_token(
    adapter: LocalFileSystemStorageAdapter,
) -> None:
    # A negative TTL mints a token that is already expired at generation
    # time — deterministic and instant, unlike sleeping past a short real
    # TTL (which is flaky: a 1s TTL plus a 1.5s sleep leaves only a ~0.5s
    # margin against wall-clock second-boundary rounding and scheduling
    # jitter, and this genuinely flaked in the full-suite run).
    url = await adapter.generate_signed_url("secret/doc.pdf", expires_in_seconds=-1)
    token = url.rsplit("/", 1)[-1]
    with pytest.raises(ValueError, match="expired"):
        adapter.verify_signed_token(token)


async def test_verify_signed_token_rejects_malformed_token(
    adapter: LocalFileSystemStorageAdapter,
) -> None:
    with pytest.raises(ValueError, match="Malformed"):
        adapter.verify_signed_token("not-a-real-token")


def test_path_resolution_rejects_traversal_outside_root(
    adapter: LocalFileSystemStorageAdapter,
) -> None:
    with pytest.raises(ValueError, match="outside storage root"):
        adapter._path_for("../../../etc/passwd")
