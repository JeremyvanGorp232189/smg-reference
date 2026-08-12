"""asyncpg pool with AGE loaded per connection."""

import asyncpg

from app.config import settings

_pool: asyncpg.Pool | None = None


async def _init_connection(conn: asyncpg.Connection) -> None:
    # AGE must be loaded before any cypher() call on this connection.
    await conn.execute("LOAD 'age';")
    # User schema FIRST so unqualified tables and CREATE TABLE resolve to the
    # schema the data actually lives in. ag_catalog must be present for AGE
    # functions but must NOT be first: with it first, CREATE TABLE lands in
    # ag_catalog instead of the data schema (produced duplicate empty
    # vocabulary/search_log tables that shadowed the real ones).
    await conn.execute('SET search_path = "$user", public, ag_catalog;')
    # Warm the pgvector module so its GUCs (hnsw.ef_search,
    # hnsw.iterative_scan) are registered on this backend and the vector
    # lane can tune them with SET LOCAL. Without a prior vector op the GUCs
    # are "unrecognized configuration parameter".
    await conn.execute("SELECT '[1]'::vector(1)")


async def _migrate_extensions(pool: asyncpg.Pool) -> None:
    """Bring the extension versions registered in the data volume up to what
    the image ships. init scripts only run on a fresh volume, so a persistent
    volume keeps whatever pgvector/AGE version first created the extension.
    If the image later ships a newer pgvector, halfvec / opclasses can be
    'does not exist' against the volume's stale registration (pgvector#628,
    immich#18469). ALTER EXTENSION ... UPDATE is a no-op when already current.
    Also ensures the vocabulary table exists on volumes created before it was
    added to the init scripts."""
    async with pool.acquire() as conn:
        for ext in ("vector", "age"):
            try:
                await conn.execute(f"ALTER EXTENSION {ext} UPDATE")
            except asyncpg.PostgresError:
                pass  # extension pinned or no newer version; safe to ignore
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS vocabulary (
                word TEXT PRIMARY KEY,
                ndoc INT NOT NULL
            )
            """
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS vocabulary_word_trgm "
            "ON vocabulary USING gin (word gin_trgm_ops)"
        )
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS search_log (
                id         BIGSERIAL PRIMARY KEY,
                caller     TEXT NOT NULL,
                query      TEXT NOT NULL,
                lanes      TEXT NOT NULL,
                n_hits     INT NOT NULL,
                top_score  REAL,
                took_ms    INT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        # top_cosine is the calibrated relevance of the best hit (0-1); unlike
        # top_score (the RRF+rerank blend) it cleanly separates real answers
        # from noise, so the miss diagnostic filters on it. Added after the
        # table shipped, hence a separate ALTER for existing volumes.
        await conn.execute("ALTER TABLE search_log ADD COLUMN IF NOT EXISTS top_cosine REAL")
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS search_log_created_at ON search_log (created_at)"
        )
        # entity co-occurrence graph for the multi-hop graph lane (on volumes
        # created before it was added to the init scripts)
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS entity_edges (
                src_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
                dst_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
                weight INT NOT NULL DEFAULT 1,
                PRIMARY KEY (src_id, dst_id),
                CHECK (src_id < dst_id)
            )
            """
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS entity_edges_src ON entity_edges (src_id)"
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS entity_edges_dst ON entity_edges (dst_id)"
        )
        # typed relationships: the semantic edges (subject -predicate-> object)
        # that turn the co-occurrence graph into a knowledge graph
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS relations (
                id         BIGSERIAL PRIMARY KEY,
                subject_id BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
                predicate  TEXT NOT NULL,
                object_id  BIGINT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
                chunk_id   BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
                UNIQUE (subject_id, predicate, object_id)
            )
            """
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS relations_subject ON relations (subject_id)"
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS relations_object ON relations (object_id)"
        )


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            dsn=settings().dsn,
            min_size=2,
            max_size=10,
            init=_init_connection,
        )
        await _migrate_extensions(_pool)
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
