"""Chunk full-text search index (Milestone 7 — Enterprise Hybrid Retrieval Engine).

Revision ID: 0006_chunk_fulltext_search
Revises: 0005_embedding_generation
Create Date: Milestone 7

Adds a functional GIN index on `to_tsvector('english', content)` to the
already-existing `chunks` table (owned by `app.modules.chunking`) —
required for `ChunkRepository.search_by_keywords`'s real PostgreSQL
full-text search (`ts_rank_cd`/`plainto_tsquery`), the sparse-search leg
of Milestone 7's hybrid retrieval engine. No new tables here; those come
in `0007_retrieval_engine.py`.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_chunk_fulltext_search"
down_revision: str | None = "0005_embedding_generation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX_NAME = "ix_chunks_content_fts"


def upgrade() -> None:
    op.execute(
        f"CREATE INDEX {_INDEX_NAME} ON chunks " "USING gin (to_tsvector('english', content))"
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX {_INDEX_NAME}")
