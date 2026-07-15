"""No-op `VirusScanPort` adapter.

Same honest-stub pattern as `app.modules.identity.infrastructure.
email_sender.LoggingEmailSender`: the port and every call site that
exercises it are real, production code, and every scan is logged — only
the actual scanning engine (ClamAV or equivalent, `SECURITY.md` §6) is
deferred. Swapping in a real engine later is a new adapter behind the
same port, not a call-site change.
"""

from app.core.logging import get_logger
from app.domain.ports.virus_scan_port import ScanResult, ScanVerdict, VirusScanPort

logger = get_logger(__name__)


class NoOpVirusScanAdapter(VirusScanPort):
    async def scan(self, content: bytes) -> ScanResult:
        logger.warning(
            "virus_scan_not_configured",
            content_size_bytes=len(content),
            message="No real malware scanning engine is wired up; treating upload as clean.",
        )
        return ScanResult(verdict=ScanVerdict.CLEAN)
