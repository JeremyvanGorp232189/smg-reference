"""Miss analysis: where does the relevant passage actually rank when a query
'misses' at Recall@10, and why?

Recall@10 counts a query as a miss if the judged passage is not in the top 10.
That number alone hides whether the system nearly found it (rank 11-30, a
ranking-depth issue recoverable by reranking) or genuinely failed (>30, an
embedding or query-quality issue). This script classifies every miss so the
true failure rate is visible instead of the headline Recall number.

Usage (stack up, .env present, an eval run committed):
  python scripts/analyze_misses.py [--run eval/results/<ts>] [--depth 50]
"""

import argparse
import csv
import json
import os
import sys
import urllib.request
from pathlib import Path


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def latest_run() -> Path:
    runs = sorted(
        p for p in Path("eval/results").iterdir()
        if p.is_dir() and (p / "per_query.csv").exists()
    )
    if not runs:
        raise SystemExit("no eval runs found")
    return runs[-1]


def search(api: str, token: str, query: str, depth: int) -> list[dict]:
    body = json.dumps({"query": query, "top_k": depth}).encode()
    req = urllib.request.Request(  # noqa: S310 - fixed localhost API
        f"{api}/search", body,
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    return json.load(urllib.request.urlopen(req))["hits"]  # noqa: S310


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="")
    parser.add_argument("--depth", type=int, default=50)
    parser.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = parser.parse_args()
    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    run = Path(args.run) if args.run else latest_run()
    fused_misses = [
        r for r in csv.DictReader(open(run / "per_query.csv"))
        if r["config"] == "fused" and float(r["recall@10"]) == 0
    ]
    # the query-set size for the failure-rate denominator: read it from the run
    # instead of assuming 200, so a smaller --limit run reports a correct rate
    metrics_path = run / "metrics.json"
    n_queries = (
        int(json.loads(metrics_path.read_text()).get("fused", {}).get("n_queries", 0))
        if metrics_path.exists()
        else 0
    ) or len(fused_misses)

    queries: dict[str, str] = {}
    with open("data/eval_slice/queries.tsv", encoding="utf-8") as f:
        for line in f:
            qid, text = line.rstrip("\n").split("\t", 1)
            queries[qid] = text
    qrels: dict[str, str] = {}
    with open("data/eval_slice/qrels.tsv", encoding="utf-8") as f:
        for line in f:
            qid, _, pid, _ = line.split()
            qrels.setdefault(qid, pid)

    near, hard, total = 0, 0, len(fused_misses)
    print(f"analysing {total} fused misses from {run.name} (retrieval depth {args.depth})\n")
    for r in fused_misses:
        qid = r["qid"]
        query = queries.get(qid, "")
        target = f"msmarco:{qrels.get(qid, '')}"
        hits = search(args.api, token, query, args.depth)
        rank = next((i for i, h in enumerate(hits, 1) if h["external_id"] == target), None)
        cosine = next(
            (h.get("vector_cosine") for h in hits if h["external_id"] == target), None
        )
        classification = "near-miss" if rank and rank <= 30 else "hard"
        if classification == "near-miss":
            near += 1
        else:
            hard += 1
        rank_str = str(rank) if rank else f">{args.depth}"
        print(f"  {qid:>8}  rank {rank_str:>4}  cos {cosine}  {classification:9}  '{query[:42]}'")

    print(
        f"\n  near-misses (found rank 11-30, ranking-depth recoverable): {near}/{total}"
        f"\n  hard (>30 or absent; ambiguous/truncated queries): {hard}/{total}"
        f"\n  true failure rate at this depth: {hard}/{n_queries} = "
        f"{100 * hard / n_queries:.1f}% of the query set"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
