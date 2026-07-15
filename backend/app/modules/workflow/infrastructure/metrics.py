"""Workflow Metrics (design explanation §7) — the first real consumer of
`app.core.metrics`' stated-but-previously-unfulfilled intent to add
per-pipeline-stage histograms alongside their owning modules.
"""

from prometheus_client import Counter, Histogram

WORKFLOW_NODE_DURATION_SECONDS = Histogram(
    "workflow_node_duration_seconds",
    "Workflow node execution duration in seconds",
    ["node_name", "outcome"],
)

WORKFLOW_NODE_EXECUTIONS_TOTAL = Counter(
    "workflow_node_executions_total",
    "Total workflow node executions",
    ["node_name", "outcome"],
)

WORKFLOW_EXECUTIONS_TOTAL = Counter(
    "workflow_executions_total",
    "Total workflow executions",
    ["status"],
)
