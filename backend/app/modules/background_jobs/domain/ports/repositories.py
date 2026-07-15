from abc import abstractmethod

from app.domain.ports.repository import RepositoryPort
from app.modules.background_jobs.domain.entities import DeadLetterEntry


class DeadLetterEntryRepositoryPort(RepositoryPort[DeadLetterEntry]):
    @abstractmethod
    async def save(self, entity: DeadLetterEntry) -> None: ...

    @abstractmethod
    async def list_all(self, *, limit: int = 20, offset: int = 0) -> list[DeadLetterEntry]: ...
