"""Chunking module enums."""

from enum import StrEnum


class ChunkType(StrEnum):
    """Structural classification of a chunk's content (this milestone's
    design explanation §1's structure-detection stage)."""

    PARAGRAPH = "paragraph"
    HEADING = "heading"
    FORMULA = "formula"
    TABLE = "table"
    CODE_BLOCK = "code_block"
    LIST = "list"
    DIAGRAM_REFERENCE = "diagram_reference"


class ChunkingStrategy(StrEnum):
    """Which leaf-chunking algorithm produced a processing job's chunks
    (design explanation §2)."""

    RECURSIVE = "recursive"
    SLIDING_WINDOW = "sliding_window"
    SEMANTIC = "semantic"
    """Structure-boundary-aware chunking (topic/section boundaries), NOT
    embedding-similarity clustering — embeddings are out of this
    milestone's scope. Named to match the requested terminology; a real
    embedding-based semantic chunker, if built later, is a distinct,
    successor capability, not a rename of this one."""


class ChunkRelationType(StrEnum):
    """The kind of relationship a `chunk_relations` row records."""

    PARENT_CHILD = "parent_child"
    SEQUENCE = "sequence"
    REFERENCES = "references"


class AuditAction(StrEnum):
    """Every auditable chunking action (SECURITY.md §7), mirroring every
    other module's stable, append-only convention."""

    JOB_SUBMITTED = "chunking.job_submitted"
    JOB_CANCELLED = "chunking.job_cancelled"
    JOB_RETRIED = "chunking.job_retried"
