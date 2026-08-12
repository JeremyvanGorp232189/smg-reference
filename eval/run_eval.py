"""Evaluation harness: per-lane ablation + fused metrics against MS MARCO qrels.

Produces eval/results/<timestamp>/:
  metrics.json    per-configuration Recall@5/@10, MRR@10, nDCG@10, mean latency
  per_query.csv   raw per-query rows (config, qid, metrics, took_ms, tokens)
  summary.md      human-readable table for the report

Drift gate: with --gate, exits non-zero when fused nDCG@10 drops more than
GATE_TOLERANCE below eval/results/baseline.json. CI runs this on every push.

Usage (API up, corpus ingested via scripts/ingest_msmarco.py):
  python eval/run_eval.py [--limit 200] [--gate]
"""

import argparse
import csv
import json
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from metrics import bootstrap_ci, mrr_at_k, ndcg_at_k, recall_at_k  # noqa: E402

DATA = Path("data/eval_slice")
RESULTS = Path("eval/results")
GATE_TOLERANCE = 0.02


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

# per configuration: extra fields merged into the /search payload
CONFIGS: dict[str, dict] = {
    "vector_only": {"lanes": ["vector"]},
    "lexical_only": {"lanes": ["lexical"]},
    "fuzzy_only": {"lanes": ["fuzzy"]},
    "literal_only": {"lanes": ["literal"]},
    "graph_only": {"lanes": ["graph"]},
    "fused": {},  # all enabled lanes, MMR on (production configuration)
    "fused_no_mmr": {"mmr": False},  # isolates the cost/benefit of MMR
    "fused_no_fuzzy": {"lanes": ["vector", "lexical", "graph", "literal"]},
    # cosine-rerank weight sweep: tune the blend from the measured frontier
    "rerank_0.00": {"cosine_weight": 0.0},
    "rerank_0.05": {"cosine_weight": 0.05},
    "rerank_0.10": {"cosine_weight": 0.10},
    "rerank_0.15": {"cosine_weight": 0.15},
    "rerank_0.20": {"cosine_weight": 0.20},
    # cross-encoder rerank depth sweep (only meaningful with RERANK_ENABLED)
    "xrerank_top15": {"rerank_top_n": 15},
    "xrerank_top30": {"rerank_top_n": 30},
    "xrerank_top50": {"rerank_top_n": 50},
    "xrerank_top100": {"rerank_top_n": 100},
    "xrerank_gate0": {"rerank_skip_above_cosine": 0.0},
    "xrerank_gate70": {"rerank_skip_above_cosine": 0.70},
}


def typo(query: str) -> str:
    """Deterministically misspell the longest word (>=5 chars): swap the two
    middle letters. Turns the clean benchmark into a typo benchmark, which is
    the fuzzy lane's actual job."""
    words = query.split()
    target_index = max(
        (i for i, w in enumerate(words) if len(w) >= 5 and w.isalpha()),
        key=lambda i: len(words[i]),
        default=None,
    )
    if target_index is None:
        return query
    word = words[target_index]
    mid = len(word) // 2
    words[target_index] = word[: mid - 1] + word[mid] + word[mid - 1] + word[mid + 1 :]
    return " ".join(words)


def load_eval_slice(limit: int) -> tuple[dict[str, str], dict[str, set[str]]]:
    queries: dict[str, str] = {}
    with open(DATA / "queries.tsv", encoding="utf-8") as f:
        for line in f:
            qid, text = line.rstrip("\n").split("\t", 1)
            queries[qid] = text
            if len(queries) >= limit:
                break
    qrels: dict[str, set[str]] = {}
    with open(DATA / "qrels.tsv", encoding="utf-8") as f:
        for line in f:
            qid, _, pid, _ = line.rstrip("\n").split("\t")
            if qid in queries:
                qrels.setdefault(qid, set()).add(f"msmarco:{pid}")
    return queries, qrels


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=200, help="queries per configuration")
    parser.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    parser.add_argument("--gate", action="store_true", help="fail on drift vs baseline.json")
    parser.add_argument(
        "--configs", default="", help="comma-separated subset (fast iteration on one lane)"
    )
    parser.add_argument(
        "--typo", action="store_true",
        help="misspell the longest word of every query (fuzzy-lane benchmark)",
    )
    args = parser.parse_args()

    configs = CONFIGS
    if args.configs:
        wanted = [c.strip() for c in args.configs.split(",")]
        unknown = [c for c in wanted if c not in CONFIGS]
        if unknown:
            print(f"unknown configs: {unknown}", file=sys.stderr)
            return 1
        configs = {name: CONFIGS[name] for name in wanted}

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    queries, qrels = load_eval_slice(args.limit)
    if args.typo:
        queries = {qid: typo(text) for qid, text in queries.items()}
        print("typo mode: longest word of every query is misspelled")
    print(f"evaluating {len(queries)} queries x {len(configs)} configurations")

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "run_eval"},
        timeout=60,
    )

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    out_dir = RESULTS / stamp
    out_dir.mkdir(parents=True, exist_ok=True)

    all_metrics: dict[str, dict[str, float | list[float]]] = {}
    per_query_rows: list[dict] = []

    for config_name, extra in configs.items():
        recalls5: list[float] = []
        recalls10: list[float] = []
        mrrs: list[float] = []
        ndcgs: list[float] = []
        latencies: list[int] = []
        token_counts: list[int] = []
        for qid, query_text in queries.items():
            relevant = qrels.get(qid, set())
            if not relevant:
                continue
            payload: dict = {"query": query_text, "top_k": 15, **extra}
            started = time.perf_counter()
            response = client.post("/search", json=payload)
            response.raise_for_status()
            took_ms = int((time.perf_counter() - started) * 1000)
            hits = response.json()["hits"]
            ranked = [h["external_id"] for h in hits if h["external_id"]]
            returned_chars = sum(len(h["content"]) for h in hits)

            r5 = recall_at_k(ranked, relevant, 5)
            r10 = recall_at_k(ranked, relevant, 10)
            mrr = mrr_at_k(ranked, relevant)
            ndcg = ndcg_at_k(ranked, relevant)
            tokens = returned_chars // 4
            per_query_rows.append({
                "config": config_name,
                "qid": qid,
                "recall@5": r5,
                "recall@10": r10,
                "mrr@10": mrr,
                "ndcg@10": ndcg,
                "took_ms": took_ms,
                "approx_tokens_returned": tokens,
            })
            recalls5.append(r5)
            recalls10.append(r10)
            mrrs.append(mrr)
            ndcgs.append(ndcg)
            latencies.append(took_ms)
            token_counts.append(tokens)

        all_metrics[config_name] = {
            "recall@5": round(statistics.mean(recalls5), 4),
            "recall@10": round(statistics.mean(recalls10), 4),
            "mrr@10": round(statistics.mean(mrrs), 4),
            "ndcg@10": round(statistics.mean(ndcgs), 4),
            # 95% bootstrap CI on the two headline metrics: the reported means
            # carry their uncertainty over this finite query set, not false
            # precision. Deterministic (seeded), so the interval is citable.
            "recall@10_ci95": list(bootstrap_ci(recalls10)),
            "ndcg@10_ci95": list(bootstrap_ci(ndcgs)),
            "mean_latency_ms": round(statistics.mean(latencies), 1),
            "p95_latency_ms": round(sorted(latencies)[int(len(latencies) * 0.95) - 1], 1),
            "mean_tokens_returned": int(statistics.mean(token_counts)),
            "n_queries": len(recalls5),
        }
        print(f"{config_name}: {all_metrics[config_name]}")

    # write artifacts
    (out_dir / "metrics.json").write_text(json.dumps(all_metrics, indent=2))
    with open(out_dir / "per_query.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(per_query_rows[0].keys()))
        writer.writeheader()
        writer.writerows(per_query_rows)

    lines = [
        "| configuration | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | mean ms | p95 ms |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, m in all_metrics.items():
        lines.append(
            f"| {name} | {m['recall@5']} | {m['recall@10']} | {m['mrr@10']} "
            f"| {m['ndcg@10']} | {m['mean_latency_ms']} | {m['p95_latency_ms']} |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n")
    print(f"results written to {out_dir}/")

    # drift gate
    baseline_path = RESULTS / "baseline.json"
    if args.gate:
        if "fused" not in all_metrics:
            print("gate skipped: fused configuration not in this run")
            return 0
        if not baseline_path.exists():
            print("no baseline.json yet; committing current run as baseline")
            baseline_path.write_text(json.dumps(all_metrics, indent=2))
            return 0
        baseline = json.loads(baseline_path.read_text())
        current = all_metrics["fused"]["ndcg@10"]
        reference = baseline["fused"]["ndcg@10"]
        if current < reference - GATE_TOLERANCE:
            print(f"DRIFT: fused nDCG@10 {current} < baseline {reference} - {GATE_TOLERANCE}")
            return 2
        print(f"gate ok: fused nDCG@10 {current} vs baseline {reference}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
