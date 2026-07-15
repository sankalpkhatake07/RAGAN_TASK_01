from enum import Enum


class ResponseFormat(str, Enum):
    MARKDOWN = "markdown"
    JSON = "json"


class AuditAction(str, Enum):
    GUARDRAIL_BLOCKED = "answer_generation.guardrail_blocked"
    """A generated answer failed a guardrail check and was withheld from
    the caller. `AuditLogEntry.metadata` records only the decision
    category (`safety`/`grounding`/`subsystem_error`) and the matched
    flag *names* — never the offending question/answer text, per
    `SECURITY.md` §5c's audit-log content rules."""
