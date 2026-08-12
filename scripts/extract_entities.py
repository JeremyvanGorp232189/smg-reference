"""Populate the entity graph: extract typed entities per chunk with Claude,
store entity->chunk mentions, then derive the co-occurrence edge set the
multi-hop graph lane traverses.

Resumable (skips chunks that already have entities), concurrent with a
rate-limit semaphore, and can prioritise the eval-relevant chunks so the graph
lane is measurable on the benchmark. After ingesting mentions it rebuilds
entity_edges from co-occurrence in one pass.

Usage (stack up, ANTHROPIC_API_KEY + EXTRACTION_ENABLED in .env):
  python scripts/extract_entities.py [--limit 5000] [--concurrency 8] [--eval-first]
"""

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "memory-service"))
from app import extraction  # noqa: E402


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def eval_external_ids() -> set[str]:
    ids: set[str] = set()
    qrels = Path("data/eval_slice/qrels.tsv")
    if qrels.exists():
        for line in qrels.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 3:
                ids.add(f"msmarco:{parts[2]}")
    return ids


async def _ingest_one(
    pool: asyncpg.Pool, chunk_id: int, content: str, sem: asyncio.Semaphore
) -> int:
    # the Claude call is the slow part and runs under the semaphore; the DB
    # write takes its own pooled connection so concurrent tasks never share one
    async with sem:
        facts, entities, relations = await extraction.extract_graph(content)
    async with pool.acquire() as conn, conn.transaction():
        for fact in facts:
            await conn.execute(
                "INSERT INTO facts (chunk_id, content) VALUES ($1, $2)", chunk_id, fact
            )
        name_to_id: dict[str, int] = {}
        for entity in entities:
            name = (entity.get("name") or "").strip()
            if not name:
                continue
            entity_id = await conn.fetchval(
                """
                INSERT INTO entities (name, kind) VALUES ($1, $2)
                ON CONFLICT (name, kind) DO UPDATE SET kind = EXCLUDED.kind
                RETURNING id
                """,
                name,
                entity.get("kind", "other"),
            )
            name_to_id[name.lower()] = entity_id
            await conn.execute(
                "INSERT INTO chunk_entities (chunk_id, entity_id) VALUES ($1, $2) "
                "ON CONFLICT DO NOTHING",
                chunk_id,
                entity_id,
            )
        # typed relations between entities named in this chunk
        for rel in relations:
            sid = name_to_id.get((rel.get("subject") or "").strip().lower())
            oid = name_to_id.get((rel.get("object") or "").strip().lower())
            predicate = (rel.get("predicate") or "").strip()
            if sid and oid and predicate and sid != oid:
                await conn.execute(
                    """
                    INSERT INTO relations (subject_id, predicate, object_id, chunk_id)
                    VALUES ($1, $2, $3, $4)
                    ON CONFLICT (subject_id, predicate, object_id) DO NOTHING
                    """,
                    sid,
                    predicate,
                    oid,
                    chunk_id,
                )
    return len(entities)


async def rebuild_edges(conn: asyncpg.Connection) -> int:
    """Co-occurrence edges: for every pair of entities sharing a chunk, weight
    is the number of shared chunks. One set-based pass over chunk_entities."""
    await conn.execute("TRUNCATE entity_edges")
    await conn.execute(
        """
        INSERT INTO entity_edges (src_id, dst_id, weight)
        SELECT a.entity_id, b.entity_id, count(*)
        FROM chunk_entities a
        JOIN chunk_entities b ON a.chunk_id = b.chunk_id AND a.entity_id < b.entity_id
        GROUP BY a.entity_id, b.entity_id
        """
    )
    return await conn.fetchval("SELECT count(*) FROM entity_edges")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--eval-first", action="store_true")
    parser.add_argument(
        "--relations-backfill", action="store_true",
        help="re-process chunks that already have entities to add typed relations",
    )
    args = parser.parse_args()
    load_env()

    # EXTRACTION_ENABLED is a string; "false" is truthy, so parse it as a bool -
    # otherwise this paid-Claude script would run even with extraction disabled
    extraction_on = os.environ.get("EXTRACTION_ENABLED", "").strip().lower() in (
        "true", "1", "yes", "on"
    )
    if not (os.environ.get("ANTHROPIC_API_KEY") and extraction_on):
        print("ANTHROPIC_API_KEY + EXTRACTION_ENABLED=true required", file=sys.stderr)
        return 1

    dsn = (
        f"postgresql://{os.environ.get('POSTGRES_USER', 'smg')}:"
        f"{os.environ['POSTGRES_PASSWORD']}@{os.environ.get('POSTGRES_HOST', 'localhost')}:"
        f"{os.environ.get('POSTGRES_PORT', '55433')}/{os.environ.get('POSTGRES_DB', 'smg')}"
    )
    pool = await asyncpg.create_pool(dsn, min_size=2, max_size=args.concurrency + 2)
    conn = await pool.acquire()

    # default: chunks without entities yet (resumable). relations-backfill:
    # chunks that have entities but no relations, to add the typed edges.
    eval_ids = eval_external_ids() if args.eval_first else set()
    if args.relations_backfill:
        rows = await conn.fetch(
            """
            SELECT c.id, c.content, d.external_id
            FROM chunks c
            JOIN source_documents d ON d.id = c.document_id
            WHERE EXISTS (SELECT 1 FROM chunk_entities ce WHERE ce.chunk_id = c.id)
              AND NOT EXISTS (SELECT 1 FROM relations r WHERE r.chunk_id = c.id)
            ORDER BY (d.external_id = ANY($1::text[])) DESC, c.id
            LIMIT $2
            """,
            list(eval_ids),
            args.limit,
        )
    else:
        rows = await conn.fetch(
            """
            SELECT c.id, c.content, d.external_id
            FROM chunks c
            JOIN source_documents d ON d.id = c.document_id
            WHERE NOT EXISTS (SELECT 1 FROM chunk_entities ce WHERE ce.chunk_id = c.id)
            ORDER BY (d.external_id = ANY($1::text[])) DESC, c.id
            LIMIT $2
            """,
            list(eval_ids),
            args.limit,
        )
    print(f"extracting entities from {len(rows)} chunks (concurrency {args.concurrency})")
    if not rows:
        edges = await rebuild_edges(conn)
        print(f"nothing to extract; rebuilt {edges} edges")
        await pool.release(conn)
        await pool.close()
        return 0

    sem = asyncio.Semaphore(args.concurrency)
    started = time.time()
    total_entities = 0
    done = 0
    for i in range(0, len(rows), 200):
        batch = rows[i : i + 200]
        results = await asyncio.gather(
            *(_ingest_one(pool, r["id"], r["content"], sem) for r in batch)
        )
        total_entities += sum(results)
        done += len(batch)
        rate = done / (time.time() - started)
        print(f"  {done}/{len(rows)} chunks, {total_entities} entities ({rate:.1f} chunks/s)",
              flush=True)

    edges = await rebuild_edges(conn)
    n_entities = await conn.fetchval("SELECT count(*) FROM entities")
    print(f"done: {n_entities} entities, {edges} co-occurrence edges "
          f"in {time.time() - started:.0f}s")
    await pool.release(conn)
    await pool.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
