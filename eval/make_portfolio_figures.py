"""Render the portfolio's result figures from committed evaluation runs.

Every number here is read from an eval artifact, never typed in. Re-running this
after a new eval run regenerates the figures, so a figure can never drift from
the run it claims to show.

Usage: python eval/make_portfolio_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path("docs/report/figures")
RESULTS = Path("eval/results")

# Validated categorical slots 1 and 2 (blue, orange) plus chart ink.
BLUE, ORANGE = "#2a78d6", "#eb6834"
SURFACE, INK, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#898781", "#e1e0d9"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "DejaVu Sans"],
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def _style(ax, xlabel: str) -> None:
    ax.set_axisbelow(True)
    ax.xaxis.grid(True)
    ax.yaxis.grid(False)
    ax.set_xlabel(xlabel, fontsize=9, color="#52514e")
    ax.spines["left"].set_color("#c3c2b7")
    ax.spines["bottom"].set_color("#c3c2b7")
    ax.tick_params(length=0, labelsize=9)


def figure_lane_ablation() -> None:
    """Which retrieval lane contributes what, on 200 labelled queries."""
    data = json.loads((RESULTS / "baseline.json").read_text(encoding="utf-8"))
    order = ["fused", "vector_only", "graph_only", "lexical_only",
             "literal_only", "fuzzy_only"]
    labels = ["Fused (all lanes)", "Vector only", "Graph only",
              "Lexical only", "Literal only", "Fuzzy only"]
    recall = [data[k]["recall@10"] for k in order]
    ndcg = [data[k]["ndcg@10"] for k in order]

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    y = range(len(order))
    h = 0.38
    ax.barh([i + h / 2 + 0.02 for i in y], recall, height=h, color=BLUE,
            label="Recall@10")
    ax.barh([i - h / 2 - 0.02 for i in y], ndcg, height=h, color=ORANGE,
            label="nDCG@10")
    for i, (r, n) in enumerate(zip(recall, ndcg, strict=True)):
        ax.text(r + 0.012, i + h / 2 + 0.02, f"{r:.3f}", va="center", fontsize=8.5)
        ax.text(n + 0.012, i - h / 2 - 0.02, f"{n:.3f}", va="center", fontsize=8.5)

    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=9, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 1.12)
    _style(ax, "Score on 200 labelled queries (higher is better)")
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT / "fig-lane-ablation.png", dpi=200)
    plt.close(fig)


def figure_before_after() -> None:
    """The measured effect of the fusion fix, on 300 closed-world questions."""
    before = json.loads((RESULTS / "ostraveen-before-fusion-fix.json").read_text("utf-8"))
    after = json.loads((RESULTS / "ostraveen.json").read_text("utf-8"))
    keys = ["recall@1", "recall@5", "recall@10", "mrr", "answer_coverage"]
    labels = ["Recall@1", "Recall@5", "Recall@10", "MRR@10", "Answer coverage"]

    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    x = range(len(keys))
    w = 0.38
    b = [before[k] for k in keys]
    a = [after[k] for k in keys]
    ax.bar([i - w / 2 - 0.01 for i in x], b, width=w, color=BLUE, label="Before fix")
    ax.bar([i + w / 2 + 0.01 for i in x], a, width=w, color=ORANGE, label="After fix")
    for i, (bv, av) in enumerate(zip(b, a, strict=True)):
        ax.text(i - w / 2 - 0.01, bv + 0.015, f"{bv:.3f}", ha="center", fontsize=8.5)
        ax.text(i + w / 2 + 0.01, av + 0.015, f"{av:.3f}", ha="center", fontsize=8.5)

    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=9, color=INK)
    ax.set_ylim(0, max(a + b) * 1.25)
    ax.set_axisbelow(True)
    ax.yaxis.grid(True)
    ax.xaxis.grid(False)
    ax.set_ylabel("Score (higher is better)", fontsize=9, color="#52514e")
    ax.spines["left"].set_color("#c3c2b7")
    ax.spines["bottom"].set_color("#c3c2b7")
    ax.tick_params(length=0, labelsize=9)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "fig-before-after.png", dpi=200)
    plt.close(fig)


def figure_coverage_by_kind() -> None:
    """Where the fix helped and where it cost, reported per question type."""
    before = json.loads((RESULTS / "ostraveen-before-fusion-fix.json").read_text("utf-8"))
    after = json.loads((RESULTS / "ostraveen.json").read_text("utf-8"))
    kinds = [k for k in after["by_kind"] if k in before["by_kind"]]
    kinds.sort(key=lambda k: after["by_kind"][k]["coverage"] - before["by_kind"][k]["coverage"])

    b = [before["by_kind"][k]["coverage"] for k in kinds]
    a = [after["by_kind"][k]["coverage"] for k in kinds]
    n = [after["by_kind"][k]["n"] for k in kinds]
    labels = [f"{k} (n={c})" for k, c in zip(kinds, n, strict=True)]

    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    y = range(len(kinds))
    h = 0.38
    ax.barh([i + h / 2 + 0.02 for i in y], b, height=h, color=BLUE, label="Before fix")
    ax.barh([i - h / 2 - 0.02 for i in y], a, height=h, color=ORANGE, label="After fix")
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, fontsize=9, color=INK)
    ax.set_xlim(0, 1.12)
    _style(ax, "Answer coverage (higher is better)")
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT / "fig-coverage-by-kind.png", dpi=200)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    figure_lane_ablation()
    figure_before_after()
    figure_coverage_by_kind()
    for name in ["fig-lane-ablation", "fig-before-after", "fig-coverage-by-kind"]:
        path = OUT / f"{name}.png"
        print(f"{path}  {path.stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
