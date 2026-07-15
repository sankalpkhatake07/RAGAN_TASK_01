"""Infrastructure/startup-level exceptions.

Distinct from the domain exception hierarchy in `app.domain.exceptions`:
these represent failures in wiring the process itself (bad configuration,
a dependency that couldn't be reached at startup), not failures of a
business use case.
"""


class InfrastructureError(Exception):
    """Base class for infrastructure/startup failures."""


class ConfigurationError(InfrastructureError):
    """Raised when required configuration is missing or invalid at startup."""


class DependencyUnavailableError(InfrastructureError):
    """Raised when a required external dependency (DB, Redis, Qdrant) cannot be reached."""

    def __init__(self, dependency_name: str, detail: str) -> None:
        self.dependency_name = dependency_name
        self.detail = detail
        super().__init__(f"{dependency_name} unavailable: {detail}")
