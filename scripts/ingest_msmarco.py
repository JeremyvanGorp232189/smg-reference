"""Ingest a bounded, judged MS MARCO subcorpus through the running API.

Strategy (standard IR practice for bounded budgets):
  1. Take the first N_QUERIES dev queries that have qrels.
  2. Include ALL their judged relevant passages (so recall is measurable).
  3. Fill up to TARGET_PASSAGES with deterministic pseudo-random distractors.

Embedding the full 8.8M passages would be wasteful; a judged subcorpus of
~200k passages produces the same metric validity for Recall@k / MRR / nDCG on
the selected query set. At ~60 tokens per passage this is ~12M Voyage tokens -
inside the 200M free tier.

Uses /ingest/batch: one HTTP call and one Voyage batch per BATCH docs.
Passages are parsed with a plain tab split, not the csv module: MS MARCO text
contains raw quote characters that break csv quoting rules.

Usage (API must be up, ROOT_TOKEN in env):
  python scripts/ingest_msmarco.py [--target 200000] [--queries 500] [--batch 100]
"""

import argparse
import os
import random
import sys
import time
from pathlib import Path

import httpx

DATA = Path("data")


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def existing_external_ids(client: httpx.Client) -> set[str]:
    """Pids already in the corpus, so an interrupted run resumes for free."""
    response = client.get("/admin/external-ids", params={"prefix": "msmarco:"})
    response.raise_for_status()
    return {eid.removeprefix("msmarco:") for eid in response.json()["external_ids"]}


def load_qrels(n_queries: int) -> tuple[dict[str, set[str]], set[str]]:
    """qid -> set(pid) for the first n_queries judged dev queries."""
    qrels: dict[str, set[str]] = {}
    with open(DATA / "qrels.dev.small.tsv", encoding="utf-8") as f:
        for line in f:
            qid, _, pid, rel = line.rstrip("\n").split("\t")
            if int(rel) > 0:
                if qid not in qrels and len(qrels) >= n_queries:
                    continue
                qrels.setdefault(qid, set()).add(pid)
    judged_pids = {pid for pids in qrels.values() for pid in pids}
    return qrels, judged_pids


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=200_000)
    parser.add_argument("--queries", type=int, default=500)
    parser.add_argument("--batch", type=int, default=100)
    parser.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = parser.parse_args()

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    qrels, judged_pids = load_qrels(args.queries)
    print(f"{len(qrels)} queries, {len(judged_pids)} judged passages")

    rng = random.Random(42)  # noqa: S311 - deterministic sampling, not cryptography
    keep_probability = args.target / 8_841_823
    limit = args.target + len(judged_pids)

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "ingest_msmarco"},
        timeout=300,
    )

    def flush(batch: list[dict]) -> None:
        if not batch:
            return
        response = client.post("/ingest/batch", json={"documents": batch})
        response.raise_for_status()

    already = existing_external_ids(client)
    if already:
        print(f"resuming: {len(already)} passages already ingested")

    # drop the HNSW index during bulk load: building it afterwards is
    # 10-20x faster than maintaining it per insert (pgvector#588)
    client.post("/admin/index/drop").raise_for_status()

    ingested = 0
    skipped = 0
    pending: list[dict] = []
    remaining_judged = set(judged_pids)
    started = time.time()

    with open(DATA / "collection.tsv", encoding="utf-8") as f:
        for line in f:
            pid, text = line.rstrip("\n").split("\t", 1)
            if not text.strip():
                continue
            is_judged = pid in remaining_judged
            # sampling stays deterministic (rng consumed identically), so an
            # interrupted run selects the same passages and skips finished ones
            if not is_judged and (ingested >= limit or rng.random() >= keep_probability):
                if ingested >= limit and not remaining_judged:
                    break
                continue
            if is_judged:
                remaining_judged.discard(pid)
            ingested += 1
            if pid in already:
                skipped += 1
            else:
                pending.append(
                    {
                        "filename": f"msmarco/{pid}.txt",
                        "content": text,
                        "topic": "msmarco",
                        "external_id": f"msmarco:{pid}",
                    }
                )
                if len(pending) >= args.batch:
                    flush(pending)
                    pending = []
            if ingested % 5000 == 0:
                rate = ingested / (time.time() - started)
                print(f"selected {ingested} ({skipped} skipped, {rate:.0f}/s)", flush=True)
    flush(pending)

    print("rebuilding HNSW index...")
    rebuild = client.post("/admin/index/rebuild", timeout=3600)
    rebuild.raise_for_status()
    print(f"index rebuilt in {rebuild.json().get('took_s', '?')}s")

    # the bulk /ingest/batch path does not maintain the vocabulary (only the
    # single /ingest does), so build it from the loaded corpus here - otherwise
    # the fuzzy lane has no lexemes to correct typos against until a manual rebuild
    print("building fuzzy-lane vocabulary...")
    vocab = client.post("/admin/vocabulary/rebuild", timeout=600)
    vocab.raise_for_status()
    print(f"vocabulary: {vocab.json().get('words', '?')} words")

    # persist the query set + qrels slice used, so the eval is reproducible
    out = DATA / "eval_slice"
    out.mkdir(exist_ok=True)
    queries: dict[str, str] = {}
    with open(DATA / "queries.dev.tsv", encoding="utf-8") as f:
        for line in f:
            qid, text = line.rstrip("\n").split("\t", 1)
            if qid in qrels:
                queries[qid] = text
    with open(out / "queries.tsv", "w", encoding="utf-8") as f:
        for qid, text in queries.items():
            f.write(f"{qid}\t{text}\n")
    with open(out / "qrels.tsv", "w", encoding="utf-8") as f:
        for qid, pids in qrels.items():
            for pid in pids:
                f.write(f"{qid}\t0\t{pid}\t1\n")

    print(f"done: {ingested} passages ingested, eval slice written to {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
