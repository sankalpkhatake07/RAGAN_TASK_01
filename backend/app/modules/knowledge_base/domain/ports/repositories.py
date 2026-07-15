from abc import abstractmethod
from uuid import UUID

from app.domain.ports.repository import RepositoryPort
from app.modules.knowledge_base.domain.entities import Document


class DocumentRepositoryPort(RepositoryPort[Document]):
    @abstractmethod
    async def save(self, entity: Document) -> None: ...

    @abstractmethod
    async def list_versions_for_title(
        self, title: str, *, tenant_id: UUID | None
    ) -> list[Document]:
        """Every version of a document sharing `title`, newest first —
        used to compute the next `version` number and to find the
        current latest (non-superseded) version to supersede."""

    @abstractmethod
    async def list_all(
        self, *, tenant_id: UUID | None, limit: int = 20, offset: int = 0
    ) -> list[Document]: ...
