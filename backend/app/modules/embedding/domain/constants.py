"""Embedding module constants."""

from typing import Final

EMBEDDING_PAYLOAD_VERSION: Final[int] = 2
"""Bumped whenever the Qdrant payload shape changes meaningfully — mirrors
`app.modules.chunking.domain.constants.CHUNKING_PIPELINE_VERSION`, stored
on every point's payload so a future payload-shape migration can detect
which points still carry the old shape. v2 (Milestone 7) added `grade`/
`language`/`version`/`parent_chunk_id` — required for retrieval's
metadata filters and parent-child context-assembly merge."""

DEFAULT_EMBEDDING_BATCH_SIZE: Final[int] = 32
"""Chunks embedded per provider call / per Qdrant upsert — batching
reduces round trips versus one call per chunk (design explanation §4)."""

QDRANT_ACTIVE_ALIAS: Final[str] = "chunks_active"
"""The Qdrant alias retrieval code should always query — points at
whichever collection the currently-active `EmbeddingVersion` owns.
Promoting a new version swaps this alias atomically; it never renames a
collection retrieval code depends on directly."""

QDRANT_COLLECTION_PREFIX: Final[str] = "chunks_v"
"""Collection naming: `{QDRANT_COLLECTION_PREFIX}{embedding_version_id}`
— one collection per embedding version, never mixed dimensions/models."""

MINIMUM_VECTOR_NORM: Final[float] = 1e-6
"""Below this L2 norm, a vector is treated as degenerate (effectively
zero) and rejected before persistence — a basic embedding quality gate."""
