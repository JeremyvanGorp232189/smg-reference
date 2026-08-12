"""Re-embed the corpus, as in the original (reembed.py).

This is the script behind the report's headline: switching the embedder is an
environment-variable change, and a full re-embed of a ~5,400-chunk corpus via
Voyage takes on the order of 90 seconds instead of hours on a local model.

Reads chunks straight from Postgres, embeds in batches with the same token
budget guard as the service, and rebuilds the HNSW index afterwards (updating
an existing graph per-row is 10-20x slower, pgvector#588).

Usage (from repo root, .env present):
  python scripts/reembed.py [--only-missing] [--batch 128]
"""

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path
from typing import cast

import asyncpg
import voyageai


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--only-missing", action="store_true", help="skip chunks that already have a vector"
    )
    parser.add_argument("--batch", type=int, default=128)
    args = parser.parse_args()

    load_env()
    api_key = os.environ.get("VOYAGE_API_KEY")
    if not api_key:
        print("VOYAGE_API_KEY not set", file=sys.stderr)
        return 1
    model = os.environ.get("VOYAGE_MODEL", "voyage-4")
    dim = int(os.environ.get("EMBED_DIM", "1024"))
    budget = int(os.environ.get("VOYAGE_MAX_TOKENS_PER_RUN", "50000000"))

    dsn = (
        f"postgresql://{os.environ.get('POSTGRES_USER', 'smg')}:"
        f"{os.environ['POSTGRES_PASSWORD']}@{os.environ.get('POSTGRES_HOST', 'localhost')}:"
        f"{os.environ.get('POSTGRES_PORT', '55433')}/{os.environ.get('POSTGRES_DB', 'smg')}"
    )
    conn = await asyncpg.connect(dsn)
    client = voyageai.AsyncClient(api_key=api_key)

    where = "WHERE embedding IS NULL" if args.only_missing else ""
    total = await conn.fetchval(f"SELECT count(*) FROM chunks {where}")  # noqa: S608
    print(f"re-embedding {total} chunks with {model} ({dim}-dim)")
    if not total:
        return 0

    print("dropping HNSW index for the duration of the run...")
    await conn.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw")

    started = time.time()
    spent_tokens = 0
    done = 0
    last_id = 0
    exit_code = 0
    try:
        while True:
            rows = await conn.fetch(
                f"SELECT id, content FROM chunks {where}"  # noqa: S608
                f"{' AND' if where else ' WHERE'} id > $1 ORDER BY id LIMIT $2",
                last_id,
                args.batch,
            )
            if not rows:
                break
            texts = [r["content"] for r in rows]
            spent_tokens += sum(len(t) for t in texts) // 4
            if spent_tokens > budget:
                print(
                    f"aborting: token budget exceeded ({spent_tokens} > {budget})",
                    file=sys.stderr,
                )
                exit_code = 2
                break
            result = await client.embed(
                texts, model=model, input_type="document", output_dimension=dim
            )
            embeddings = cast("list[list[float]]", result.embeddings)
            await conn.executemany(
                "UPDATE chunks SET embedding = $2::vector WHERE id = $1",
                [
                    (row["id"], "[" + ",".join(f"{x:.6f}" for x in emb) + "]")
                    for row, emb in zip(rows, embeddings, strict=True)
                ],
            )
            last_id = rows[-1]["id"]
            done += len(rows)
            if done % 1024 < args.batch:
                rate = done / (time.time() - started)
                print(f"{done}/{total} ({rate:.0f} chunks/s)", flush=True)
    finally:
        # the index must come back even on abort or crash: without it the
        # vector lane silently degrades to sequential scans
        print("rebuilding HNSW index...")
        await conn.execute("SET maintenance_work_mem = '512MB'")
        await conn.execute(
            """
            CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks
            USING hnsw ((embedding::halfvec(1024)) halfvec_cosine_ops)
            WITH (m = 16, ef_construction = 64)
            """
        )
        await conn.close()

    elapsed = time.time() - started
    print(f"done: {done} chunks in {elapsed:.0f}s (~{spent_tokens} tokens)")
    return exit_code


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
