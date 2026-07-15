"""Local, deterministic (no-LLM) text heuristics for the
`question_classification` and `query_expansion` nodes.

No shared tokenizer/stopword/keyword-extraction utility exists anywhere
in the codebase (confirmed by search) — `retrieval.infrastructure.
rerankers.lexical_overlap` and `embedding.infrastructure.providers.
hashing` each define their own module-private regex tokenizer rather
than share one across modules, and `retrieval`/`chunking` each duplicate
their own `CHARACTERS_PER_TOKEN_ESTIMATE` constant with an explicit
comment choosing local duplication over a cross-module import. This
module follows that same established convention.
"""

import re
from typing import Final

_TOKEN_PATTERN: Final = re.compile(r"[A-Za-z0-9]+")

_STOPWORDS: Final[frozenset[str]] = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "of",
        "to",
        "in",
        "on",
        "at",
        "for",
        "with",
        "and",
        "or",
        "but",
        "if",
        "then",
        "so",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "i",
        "you",
        "we",
        "they",
        "he",
        "she",
        "please",
        "can",
        "could",
        "would",
        "should",
        "will",
    }
)

_SUBJECT_KEYWORDS: Final[dict[str, frozenset[str]]] = {
    "mathematics": frozenset(
        {
            "equation",
            "algebra",
            "geometry",
            "calculus",
            "integral",
            "derivative",
            "matrix",
            "theorem",
            "polynomial",
            "trigonometry",
            "probability",
        }
    ),
    "physics": frozenset(
        {
            "force",
            "velocity",
            "acceleration",
            "energy",
            "momentum",
            "gravity",
            "electric",
            "magnetic",
            "circuit",
            "thermodynamics",
            "wave",
            "optics",
        }
    ),
    "chemistry": frozenset(
        {
            "reaction",
            "molecule",
            "atom",
            "compound",
            "acid",
            "base",
            "bond",
            "element",
            "periodic",
            "solution",
            "catalyst",
            "equilibrium",
        }
    ),
    "biology": frozenset(
        {
            "cell",
            "organism",
            "gene",
            "dna",
            "photosynthesis",
            "enzyme",
            "ecosystem",
            "evolution",
            "protein",
            "tissue",
            "chromosome",
        }
    ),
}

_INTENT_KEYWORDS: Final[dict[str, frozenset[str]]] = {
    "definition": frozenset({"what", "define", "meaning", "definition"}),
    "explanation": frozenset({"why", "explain", "how", "reason", "cause"}),
    "calculation": frozenset({"calculate", "find", "solve", "compute", "evaluate"}),
    "comparison": frozenset({"difference", "compare", "versus", "vs", "between"}),
}


def tokenize(text: str) -> list[str]:
    """Lowercase alnum tokenizer, mirrors the pattern used in
    `retrieval.infrastructure.rerankers.lexical_overlap` and
    `embedding.infrastructure.providers.hashing`."""

    return _TOKEN_PATTERN.findall(text.lower())


def significant_keywords(text: str, *, limit: int = 8) -> list[str]:
    """Tokens minus stopwords minus single-characters, order-preserving,
    de-duplicated — the deterministic "expansion" signal `query_expansion`
    appends to the original query text."""

    seen: set[str] = set()
    keywords: list[str] = []
    for token in tokenize(text):
        if token in _STOPWORDS or len(token) < 3 or token in seen:
            continue
        seen.add(token)
        keywords.append(token)
        if len(keywords) >= limit:
            break
    return keywords


def classify_subject(tokens: set[str]) -> str | None:
    best_subject: str | None = None
    best_hits = 0
    for subject, keywords in _SUBJECT_KEYWORDS.items():
        hits = len(tokens & keywords)
        if hits > best_hits:
            best_hits = hits
            best_subject = subject
    return best_subject


def classify_intent(tokens: set[str]) -> str | None:
    for intent, keywords in _INTENT_KEYWORDS.items():
        if tokens & keywords:
            return intent
    return None
