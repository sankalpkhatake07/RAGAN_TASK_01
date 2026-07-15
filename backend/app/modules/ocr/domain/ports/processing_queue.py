"""Background OCR processing queue port.

Module-local (not foundation) — no other module needs this yet. Backed
for this milestone by an in-process `BackgroundTasks`-driven adapter
(`app.modules.ocr.infrastructure.background_processor`); designed so a
future platform-wide Redis Streams queue (`docs/ROADMAP.md` Milestone 5)
is a pure adapter swap behind this same port, no call-site changes.
"""

from abc import ABC, abstractmethod
from uuid import UUID


class OCRProcessingQueuePort(ABC):
    @abstractmethod
    async def enqueue(self, ocr_job_id: UUID) -> None:
        """Schedule `ocr_job_id` for background processing. Returns
        immediately — processing happens out of band."""
