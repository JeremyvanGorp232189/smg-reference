"""Render report-ready figures from an eval run.

Turns eval/results/<timestamp>/metrics.json + per_query.csv into PNGs:
  ablation_quality.png    grouped bars: Recall@5/@10, MRR@10, nDCG@10 per config
  ablation_latency.png    mean + p95 latency per configuration
  tokens_returned.png     mean tokens returned to the agent per configuration

Usage:
  python eval/make_figures.py [eval/results/<timestamp>]  (default: latest run)
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path("eval/results")
QUALITY_METRICS = ["recall@5", "recall@10", "mrr@10", "ndcg@10"]


def latest_run() -> Path:
    runs = sorted(p for p in RESULTS.iterdir() if p.is_dir() and (p / "metrics.json").exists())
    if not runs:
        raise SystemExit("no eval runs found; run `make eval` first")
    return runs[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Render report figures from an eval run.")
    parser.add_argument(
        "run_dir", nargs="?", help="eval/results/<timestamp> (default: latest run)"
    )
    args = parser.parse_args()
    run_dir = Path(args.run_dir) if args.run_dir else latest_run()
    metrics_path = run_dir / "metrics.json"
    if not metrics_path.exists():
        raise SystemExit(f"no metrics.json in {run_dir}; run `make eval` first")
    metrics: dict[str, dict[str, float]] = json.loads(metrics_path.read_text())
    configs = list(metrics.keys())

    # quality: grouped bars
    fig, ax = plt.subplots(figsize=(10, 5))
    width = 0.8 / len(QUALITY_METRICS)
    for i, metric in enumerate(QUALITY_METRICS):
        bar_x = [j + i * width for j in range(len(configs))]
        ax.bar(bar_x, [metrics[c][metric] for c in configs], width, label=metric)
    centers = [j + width * (len(QUALITY_METRICS) - 1) / 2 for j in range(len(configs))]
    ax.set_xticks(centers)
    ax.set_xticklabels(configs, rotation=20, ha="right")
    ax.set_ylabel("score")
    ax.set_ylim(0, 1)
    n_queries = metrics[configs[0]]["n_queries"]
    ax.set_title(f"Retrieval quality per configuration (n={n_queries:.0f} queries)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(run_dir / "ablation_quality.png", dpi=160)

    # latency: mean + p95
    fig, ax = plt.subplots(figsize=(9, 4.5))
    xs = range(len(configs))
    means = [metrics[c]["mean_latency_ms"] for c in configs]
    p95s = [metrics[c]["p95_latency_ms"] for c in configs]
    ax.bar([x - 0.2 for x in xs], means, 0.4, label="mean ms")
    ax.bar([x + 0.2 for x in xs], p95s, 0.4, label="p95 ms")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(configs, rotation=20, ha="right")
    ax.set_ylabel("latency (ms)")
    ax.set_title("Query latency per configuration")
    ax.legend()
    fig.tight_layout()
    fig.savefig(run_dir / "ablation_latency.png", dpi=160)

    # tokens returned to the agent
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(list(xs), [metrics[c]["mean_tokens_returned"] for c in configs], 0.5, color="#4a6fa5")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(configs, rotation=20, ha="right")
    ax.set_ylabel("approx. tokens returned")
    ax.set_title("Payload returned to the agent per configuration")
    fig.tight_layout()
    fig.savefig(run_dir / "tokens_returned.png", dpi=160)

    print(f"figures written to {run_dir}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
