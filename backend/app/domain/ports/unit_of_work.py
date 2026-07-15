"""Unit of Work port.

Coordinates a single transactional boundary across one or more
repositories, so an application service commits or rolls back exactly one
transaction per use case rather than each repository managing its own.
"""

from abc import ABC, abstractmethod
from types import TracebackType


class UnitOfWorkPort(ABC):
    """Async context-manager transactional boundary."""

    @abstractmethod
    async def __aenter__(self) -> "UnitOfWorkPort":
        """Begin the unit of work (open a transactional session)."""

    @abstractmethod
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Commit on clean exit, roll back if an exception propagated."""

    @abstractmethod
    async def commit(self) -> None:
        """Commit the current transaction."""

    @abstractmethod
    async def rollback(self) -> None:
        """Roll back the current transaction."""
