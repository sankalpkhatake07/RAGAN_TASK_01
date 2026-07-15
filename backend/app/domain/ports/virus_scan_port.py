"""Malware/virus scan port.

Per `SECURITY.md` §6, every uploaded file is scanned before it is
persisted to object storage or handed to any processing pipeline. This
port is the scan hook; the concrete engine (ClamAV or equivalent) is a
deferred infrastructure choice — see `NoOpVirusScanAdapter`'s docstring
for why a real, honest stub is used for now rather than a mock.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum


class ScanVerdict(StrEnum):
    CLEAN = "clean"
    INFECTED = "infected"
    SCAN_UNAVAILABLE = "scan_unavailable"


@dataclass(frozen=True, slots=True)
class ScanResult:
    verdict: ScanVerdict
    signature: str | None = None
    """The matched malware signature name, if `verdict == INFECTED`."""


class VirusScanPort(ABC):
    @abstractmethod
    async def scan(self, content: bytes) -> ScanResult:
        """Scan `content` and return a verdict.

        `SCAN_UNAVAILABLE` is a distinct outcome from `CLEAN` — callers
        decide their own fail-open/fail-closed policy for an unavailable
        scanner; this port never silently treats "couldn't scan" as
        "safe."
        """
