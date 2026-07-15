"""Unit test for the no-op virus scan adapter."""

from app.domain.ports.virus_scan_port import ScanVerdict
from app.infrastructure.security.noop_virus_scan_adapter import NoOpVirusScanAdapter


async def test_scan_always_returns_clean() -> None:
    adapter = NoOpVirusScanAdapter()
    result = await adapter.scan(b"any content")
    assert result.verdict == ScanVerdict.CLEAN
    assert result.signature is None
