"""Local vs cloud embedder throughput on identical corpus chunks.

Reproduces the report's embedder claim as a measurement: the original moved
from a local Ollama embedder to Voyage because re-embedding the corpus took
hours locally and ~90 seconds via the API. This script embeds the same N
chunks from the live database through each backend and projects full-corpus
wall-clock from measured throughput.

Results are written to docs/report/figures/embedder-benchmark.md.

Usage (stack up, .env present, Ollama reachable for the local rows):
  python scripts/benchmark_embedders.py [--chunks 256]
"""

import argparse
import asyncio
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import httpx
import voyageai

OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
LOCAL_MODELS = ["bge-m3", "nomic-embed-text"]  # original default first
OUT = Path("docs/report/figures/embedder-benchmark.md")


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


async def fetch_chunks(n: int) -> tuple[list[str], int]:
    dsn = (
        f"postgresql://{os.environ.get('POSTGRES_USER', 'smg')}:"
        f"{os.environ['POSTGRES_PASSWORD']}@{os.environ.get('POSTGRES_HOST', 'localhost')}:"
        f"{os.environ.get('POSTGRES_PORT', '55433')}/{os.environ.get('POSTGRES_DB', 'smg')}"
    )
    conn = await asyncpg.connect(dsn)
    rows = await conn.fetch("SELECT content FROM chunks ORDER BY id LIMIT $1", n)
    total = await conn.fetchval("SELECT count(*) FROM chunks")
    await conn.close()
    return [r["content"] for r in rows], total


async def bench_voyage(texts: list[str]) -> float:
    client = voyageai.AsyncClient(api_key=os.environ["VOYAGE_API_KEY"])
    model = os.environ.get("VOYAGE_MODEL", "voyage-4")
    started = time.perf_counter()
    for i in range(0, len(texts), 128):
        await client.embed(
            texts[i : i + 128], model=model, input_type="document", output_dimension=1024
        )
    return time.perf_counter() - started


async def bench_ollama(texts: list[str], model: str) -> float | None:
    async with httpx.AsyncClient(timeout=600) as client:
        try:  # warm the model so load time is not billed to throughput
            await client.post(f"{OLLAMA}/api/embed", json={"model": model, "input": "warmup"})
        except httpx.HTTPError:
            return None
        started = time.perf_counter()
        for i in range(0, len(texts), 32):
            response = await client.post(
                f"{OLLAMA}/api/embed", json={"model": model, "input": texts[i : i + 32]}
            )
            response.raise_for_status()
        return time.perf_counter() - started


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunks", type=int, default=256)
    args = parser.parse_args()
    load_env()

    texts, corpus_size = await fetch_chunks(args.chunks)
    mean_chars = statistics.mean(len(t) for t in texts)
    print(f"benchmarking {len(texts)} chunks (mean {mean_chars:.0f} chars), "
          f"corpus = {corpus_size} chunks")

    rows: list[tuple[str, str, float]] = []

    took = await bench_voyage(texts)
    rows.append(("voyage-4 (cloud API)", "1024", took))
    print(f"voyage-4: {took:.1f}s ({len(texts) / took:.1f} chunks/s)")

    for model in LOCAL_MODELS:
        local_took = await bench_ollama(texts, model)
        if local_took is None:
            print(f"{model}: ollama unreachable, skipped")
            continue
        dim = "1024" if model == "bge-m3" else "768"
        rows.append((f"{model} (local Ollama, CPU)", dim, local_took))
        print(f"{model}: {local_took:.1f}s ({len(texts) / local_took:.1f} chunks/s)")

    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    lines = [
        f"# Embedder throughput benchmark (generated {stamp})",
        "",
        f"Identical {len(texts)} chunks from the live corpus (mean {mean_chars:.0f} chars);",
        f"full-corpus projection for {corpus_size} chunks. Machine: local workstation;",
        "Ollama on CPU, as in the original placement environment.",
        "Regenerate: python scripts/benchmark_embedders.py",
        "",
        "| backend | dim | sample wall-clock | chunks/s | projected full corpus |",
        "|---|---|---|---|---|",
    ]
    for name, dim, took in rows:
        rate = len(texts) / took
        projected = corpus_size / rate
        projected_h = (
            f"{projected / 3600:.1f} h" if projected > 5400 else f"{projected / 60:.1f} min"
        )
        lines.append(f"| {name} | {dim} | {took:.1f}s | {rate:.1f} | {projected_h} |")
    OUT.write_text("\n".join(lines) + "\n")
    print(f"written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
