"""Score retrieval against the Ostraveen golden question set.

Two different things are measured, because they answer different questions:

  document recall  did the retriever surface the document that holds the fact?
  answer coverage  did the returned text actually contain the answer string?

Answer coverage is the stricter and more honest measure. A retriever can rank
the right document at position one and still return a snippet that omits the
sentence carrying the fact, in which case a model reading those snippets cannot
answer. Reporting only document recall hides that failure.

Because the corpus is closed-world and invented, a correct answer cannot come
from the model's pretraining. That is the whole reason this corpus exists.

Usage:
  python scripts/eval_ostraveen.py --corpus data/ostraveen --n 300
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

import httpx


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def normalise(text: str) -> str:
    return text.lower().replace(".", "").replace(",", "").replace("eur ", "")


def bootstrap_ci(values: list[float], resamples: int = 2000,
                 seed: int = 7) -> tuple[float, float]:
    """Percentile bootstrap. A point estimate without an interval invites
    reading noise as signal."""
    if not values:
        return (0.0, 0.0)
    r = random.Random(seed)  # noqa: S311 - resampling, not crypto
    n = len(values)
    means = []
    for _ in range(resamples):
        means.append(statistics.fmean(r.choices(values, k=n)))
    means.sort()
    return (means[int(0.025 * resamples)], means[int(0.975 * resamples)])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/ostraveen")
    ap.add_argument("--n", type=int, default=300, help="questions to sample")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--seed", type=int, default=20260728)
    ap.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    ap.add_argument("--out", default="", help="write results json here")
    ap.add_argument("--min-cosine", type=float, default=0.0)
    args = ap.parse_args()

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    gold_path = Path(args.corpus) / "_goldset.jsonl"
    if not gold_path.exists():
        print(f"golden set not found: {gold_path}", file=sys.stderr)
        return 1

    gold = [json.loads(line) for line in gold_path.read_text(encoding="utf-8").splitlines()]
    rng = random.Random(args.seed)  # noqa: S311 - reproducible sampling
    sample = rng.sample(gold, k=min(args.n, len(gold)))

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "eval_ostraveen"},
        timeout=120,
    )

    per_kind: dict[str, list[dict]] = defaultdict(list)
    recall_at = {1: [], 5: [], 10: []}
    rr_scores: list[float] = []
    coverage: list[float] = []
    latencies: list[int] = []
    misses: list[dict] = []

    def search(question: str) -> dict:
        """One query, retried through a dropped connection.

        A run of several hundred queries outlives connections: the service gets
        restarted, a tunnel drops, a proxy times out. Those arrive as transport
        errors rather than status codes, and losing the whole run to one of them
        near the end wastes every query before it.
        """
        for attempt in range(5):
            try:
                resp = client.post("/search", json={
                    "query": question,
                    "top_k": args.top_k,
                    "min_cosine": args.min_cosine,
                })
            except httpx.TransportError as exc:
                print(f"  connection lost ({exc.__class__.__name__}), "
                      f"retry {attempt + 1}/5", flush=True)
                time.sleep(3 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        raise SystemExit("search failed after 5 attempts, giving up")

    started = time.time()
    for i, item in enumerate(sample, 1):
        payload = search(item["question"])
        hits = payload["hits"]
        latencies.append(payload["took_ms"])

        want = item["source_path"]
        ranks = [n for n, h in enumerate(hits, 1) if h["filename"] == want]
        rank = ranks[0] if ranks else None

        for k in recall_at:
            recall_at[k].append(1.0 if rank is not None and rank <= k else 0.0)
        rr_scores.append(1.0 / rank if rank else 0.0)

        answer = normalise(item["answer"])
        blob = normalise(" ".join(h["content"] for h in hits))
        covered = 1.0 if answer in blob else 0.0
        coverage.append(covered)

        per_kind[item["kind"]].append({"rank": rank, "covered": covered})
        if not covered:
            misses.append({
                "question": item["question"], "answer": item["answer"],
                "kind": item["kind"], "rank": rank,
                "top_cosine": hits[0].get("vector_cosine") if hits else None,
            })

        if i % 25 == 0:
            print(f"  {i}/{len(sample)} ...", flush=True)

    elapsed = time.time() - started
    cov_lo, cov_hi = bootstrap_ci(coverage)
    r10_lo, r10_hi = bootstrap_ci(recall_at[10])

    print()
    print(f"questions        : {len(sample)}")
    print(f"corpus           : {args.corpus}")
    print(f"document recall@1 : {statistics.fmean(recall_at[1]):.3f}")
    print(f"document recall@5 : {statistics.fmean(recall_at[5]):.3f}")
    print(f"document recall@10: {statistics.fmean(recall_at[10]):.3f} "
          f"[{r10_lo:.3f}, {r10_hi:.3f}]")
    print(f"MRR@{args.top_k}          : {statistics.fmean(rr_scores):.3f}")
    print(f"answer coverage   : {statistics.fmean(coverage):.3f} "
          f"[{cov_lo:.3f}, {cov_hi:.3f}]")
    print(f"median latency    : {statistics.median(latencies):.0f} ms")
    print(f"wall clock        : {elapsed / 60:.1f} min")

    print("\nby question kind:")
    for kind in sorted(per_kind):
        rows = per_kind[kind]
        cov = statistics.fmean(r["covered"] for r in rows)
        hit = statistics.fmean(1.0 if r["rank"] else 0.0 for r in rows)
        print(f"  {kind:10s} n={len(rows):4d}  recall@{args.top_k}={hit:.3f}  coverage={cov:.3f}")

    if misses:
        print(f"\n{len(misses)} questions where the answer never appeared:")
        for m in misses[:10]:
            print(f"  [{m['kind']}] {m['question'][:64]}")
            print(f"      wanted: {m['answer'][:60]}  rank={m['rank']}  "
                  f"cos={m['top_cosine']}")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "questions": len(sample),
            "corpus": args.corpus,
            "recall@1": statistics.fmean(recall_at[1]),
            "recall@5": statistics.fmean(recall_at[5]),
            "recall@10": statistics.fmean(recall_at[10]),
            "recall@10_ci95": [r10_lo, r10_hi],
            "mrr": statistics.fmean(rr_scores),
            "answer_coverage": statistics.fmean(coverage),
            "answer_coverage_ci95": [cov_lo, cov_hi],
            "median_latency_ms": statistics.median(latencies),
            "by_kind": {
                k: {
                    "n": len(v),
                    "recall": statistics.fmean(1.0 if r["rank"] else 0.0 for r in v),
                    "coverage": statistics.fmean(r["covered"] for r in v),
                } for k, v in per_kind.items()
            },
            "misses": misses[:100],
        }, indent=2), encoding="utf-8")
        print(f"\nwrote {args.out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
