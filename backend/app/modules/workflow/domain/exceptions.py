"""Workflow domain exceptions."""

from app.domain.exceptions import ConflictError, NotFoundError, UpstreamUnavailableError


class WorkflowExecutionNotFoundError(NotFoundError):
    code = "WORKFLOW_EXECUTION_NOT_FOUND"


class WorkflowExecutionNotCancellableError(ConflictError):
    code = "WORKFLOW_EXECUTION_NOT_CANCELLABLE"


class WorkflowExecutionNotResumableError(ConflictError):
    code = "WORKFLOW_EXECUTION_NOT_RESUMABLE"


class WorkflowNodeTimeoutError(UpstreamUnavailableError):
    """Raised when a node exceeds `Settings.workflow_node_timeout_seconds`
    even after every retry attempt."""

    code = "WORKFLOW_NODE_TIMEOUT"


class WorkflowCircuitOpenError(UpstreamUnavailableError):
    """Raised when a node's circuit breaker is open — the node is
    short-circuited to its fallback path without even attempting
    execution (design explanation §5)."""

    code = "WORKFLOW_CIRCUIT_OPEN"
