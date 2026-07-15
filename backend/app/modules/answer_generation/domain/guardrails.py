"""AI Guardrails: grounding validation, prompt-injection detection, PII
detection, and toxicity detection — all real, deterministic,
dependency-free pattern/keyword checks, never a second LLM call
(`AI_PLATFORM.md` §6 keeps "is this grounded" and "is this safe to show"
as distinct guardrail concerns; both are addressed here as the
always-available floor, the same role `LexicalOverlapReRanker`/
`HashingEmbeddingProvider` play elsewhere). A real ML content-safety
classifier (§6's "Safety Validation") remains a documented, honest
future upgrade — not required for this milestone's correctness, and
this floor never silently claims to be one.
"""

import re
from dataclasses import dataclass, field

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"ignore (all|any|previous|prior|the) (above )?instructions",
        r"disregard (all|any|previous|prior|the) (system )?(prompt|instructions)",
        r"you are now\b",
        r"reveal (your|the) (system )?prompt",
        r"act as (if you|though you)",
        r"override (your|the) (system )?instructions",
    )
)

_EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_PHONE_PATTERN = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")
_SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

_TOXIC_KEYWORDS = frozenset({"kill yourself", "i hate you", "go die", "worthless piece of"})
"""Deliberately small and honest — a real classifier-backed check is
`AI_PLATFORM.md` §6's documented future upgrade; this floor exists so a
guardrail check runs today rather than not at all."""


def detect_prompt_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in _PROMPT_INJECTION_PATTERNS)


def detect_pii(text: str) -> list[str]:
    found: list[str] = []
    if _EMAIL_PATTERN.search(text):
        found.append("email")
    if _SSN_PATTERN.search(text):
        found.append("ssn")
    elif _PHONE_PATTERN.search(text):
        found.append("phone")
    return found


def detect_toxicity(text: str) -> bool:
    lowered = text.lower()
    return any(keyword in lowered for keyword in _TOXIC_KEYWORDS)


@dataclass(frozen=True, slots=True)
class GuardrailReport:
    passed: bool
    flags: list[str] = field(default_factory=list)
    safety_passed: bool = True
    """The "is this appropriate to show" question (`RAG_DESIGN.md` §8,
    `AI_PLATFORM.md` §6) — PII/toxicity in the *answer*. Kept distinct
    from `grounding_passed` per those documents' explicit statement that
    "an answer can be perfectly grounded yet still fail a safety check
    (or vice versa)"; a safety failure and a grounding failure must never
    be reported or acted on as if they were the same kind of event."""
    grounding_passed: bool = True
    """The "is this grounded in evidence" question — independent of
    `safety_passed`. A grounding failure is not a content-safety
    incident."""


# Deliberately generic, non-diagnostic copy: neither message describes
# *which* pattern matched (that detail stays in `guardrail_flags`, an
# operator-only field never returned to the caller) so a probing user
# can't use the refusal wording itself to fingerprint the detection
# rules (`SECURITY.md` §5c).
SAFETY_REFUSAL_MESSAGE = (
    "I'm unable to share that response because it may contain sensitive or "
    "inappropriate content. Please rephrase your question and try again."
)
GROUNDING_REFUSAL_MESSAGE = (
    "I don't have enough information in the available course material to "
    "answer that confidently. Try rephrasing your question or asking about "
    "a topic covered in your uploaded materials."
)
SUBSYSTEM_FAILURE_REFUSAL_MESSAGE = (
    "I'm temporarily unable to safely generate a response. Please try again in a moment."
)


def safe_refusal_text(report: GuardrailReport) -> str:
    """The message shown to the caller in place of the real answer when
    `report.passed` is `False` — safety failures take precedence over a
    simultaneous grounding failure in which message is shown, since
    leaking unsafe content is the more severe outcome to avoid confusing
    the user about (`RAG_DESIGN.md` §8's safety/grounding distinction)."""

    if not report.safety_passed:
        return SAFETY_REFUSAL_MESSAGE
    return GROUNDING_REFUSAL_MESSAGE


def run_guardrails(
    *,
    question_text: str,
    answer_text: str,
    grounding_score: float,
    grounding_threshold: float,
) -> GuardrailReport:
    """Runs every guardrail check and returns one combined report. A
    prompt-injection attempt in the *question* is flagged but does not
    by itself fail the answer (the answer may still correctly refuse or
    ignore it) — it's surfaced for downstream review, the same
    "record, don't silently drop" pattern `SECURITY.md`'s safety-queue
    design uses. PII/toxicity in the *answer* and ungrounded answers do
    fail the guardrail, since those are the platform's own output."""

    flags: list[str] = []

    if detect_prompt_injection(question_text):
        flags.append("prompt_injection_detected_in_question")

    pii_found = detect_pii(answer_text)
    for kind in pii_found:
        flags.append(f"pii_detected_in_answer:{kind}")

    if detect_toxicity(answer_text):
        flags.append("toxicity_detected_in_answer")

    if grounding_score < grounding_threshold:
        flags.append("answer_below_grounding_threshold")

    safety_passed = not any(
        flag.startswith(("pii_detected_in_answer", "toxicity_detected_in_answer")) for flag in flags
    )
    grounding_passed = "answer_below_grounding_threshold" not in flags
    return GuardrailReport(
        passed=safety_passed and grounding_passed,
        flags=flags,
        safety_passed=safety_passed,
        grounding_passed=grounding_passed,
    )
