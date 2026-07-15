"""Base use-case interface.

Every application service (`SubmitQuestionService`, `GenerateAnswerService`,
etc., added by future business modules) implements this, giving the API
layer one uniform way to invoke any use case regardless of what it does
internally (CODING_STANDARDS.md §15).
"""

from abc import ABC, abstractmethod


class UseCase[RequestT, ResponseT](ABC):
    """A single, named business operation with one entry point."""

    @abstractmethod
    async def execute(self, request: RequestT) -> ResponseT:
        """Execute the use case and return its result.

        Implementations raise a typed `app.domain.exceptions.DomainError`
        subclass on failure rather than returning a sentinel/error value.
        """
