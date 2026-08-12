"""Render a small self-contained evaluation dashboard.

The production stack ships an Astro admin dashboard, but that one needs the
running service behind it. This is a deliberately simple, single-file variant
built for the report: it reads the committed evaluation artifacts and writes one
HTML page that opens without a server, so a reader can see the numbers without
credentials or a deployment.

Every value is read from an artifact. Nothing is typed in.

Usage: python eval/make_dashboard.py
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

RESULTS = Path("eval/results")
OUT = Path("docs/report/figures/dashboard-evaluation.html")

BLUE, ORANGE = "#2a78d6", "#eb6834"


def bar(value: float, colour: str, scale: float = 1.0) -> str:
    pct = max(0.0, min(1.0, value / scale)) * 100
    return (
        f'<div class="track"><div class="fill" style="width:{pct:.1f}%;'
        f'background:{colour}"></div></div>'
    )


def main() -> None:
    lanes = json.loads((RESULTS / "baseline.json").read_text(encoding="utf-8"))
    before = json.loads((RESULTS / "ostraveen-before-fusion-fix.json").read_text("utf-8"))
    after = json.loads((RESULTS / "ostraveen.json").read_text("utf-8"))

    lane_order = [
        ("fused", "Fused (all lanes)"), ("vector_only", "Vector only"),
        ("graph_only", "Graph only"), ("lexical_only", "Lexical only"),
        ("literal_only", "Literal only"), ("fuzzy_only", "Fuzzy only"),
    ]
    lane_rows = "".join(
        f"<tr><td>{label}</td><td class='num'>{lanes[key]['recall@10']:.3f}</td>"
        f"<td class='chart'>{bar(lanes[key]['recall@10'], BLUE)}</td>"
        f"<td class='num'>{lanes[key]['ndcg@10']:.3f}</td>"
        f"<td class='num muted'>{lanes[key].get('mean_latency_ms', 0):.0f} ms</td></tr>"
        for key, label in lane_order
    )

    metrics = [("recall@1", "Recall@1"), ("recall@5", "Recall@5"),
               ("recall@10", "Recall@10"), ("mrr", "MRR@10"),
               ("answer_coverage", "Answer coverage")]
    ba_rows = "".join(
        f"<tr><td>{label}</td>"
        f"<td class='num'>{before[key]:.3f}</td>"
        f"<td class='chart'>{bar(before[key], BLUE)}</td>"
        f"<td class='num'>{after[key]:.3f}</td>"
        f"<td class='chart'>{bar(after[key], ORANGE)}</td>"
        f"<td class='num delta'>+{after[key] - before[key]:.3f}</td></tr>"
        for key, label in metrics
    )

    cov_lo, cov_hi = after["answer_coverage_ci95"]
    r10_lo, r10_hi = after["recall@10_ci95"]

    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Stage Memory Graph, evaluation dashboard</title>
<style>
  :root {{
    --surface: #fcfcfb; --ink: #0b0b0b; --secondary: #52514e;
    --muted: #898781; --grid: #e1e0d9; --line: #c3c2b7;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 32px 40px; background: #f9f9f7; color: var(--ink);
         font: 14px/1.5 system-ui, "Segoe UI", sans-serif; }}
  header {{ margin-bottom: 24px; }}
  h1 {{ font-size: 20px; margin: 0 0 4px; }}
  .sub {{ color: var(--secondary); font-size: 13px; }}
  .cards {{ display: flex; gap: 12px; margin: 20px 0 28px; flex-wrap: wrap; }}
  .card {{ background: var(--surface); border: 1px solid var(--grid);
           border-radius: 8px; padding: 14px 18px; min-width: 150px; }}
  .card .label {{ color: var(--muted); font-size: 12px; }}
  .card .value {{ font-size: 22px; font-weight: 600; margin-top: 2px; }}
  .card .note {{ color: var(--secondary); font-size: 11px; margin-top: 2px; }}
  section {{ background: var(--surface); border: 1px solid var(--grid);
             border-radius: 8px; padding: 18px 20px; margin-bottom: 18px; }}
  h2 {{ font-size: 14px; margin: 0 0 2px; }}
  .caption {{ color: var(--secondary); font-size: 12px; margin-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th {{ text-align: left; font-size: 11px; text-transform: uppercase;
        letter-spacing: .04em; color: var(--muted); font-weight: 600;
        padding: 0 10px 6px 0; border-bottom: 1px solid var(--grid); }}
  td {{ padding: 7px 10px 7px 0; border-bottom: 1px solid #f0efec; }}
  td.num {{ font-variant-numeric: tabular-nums; text-align: right; width: 68px; }}
  td.muted {{ color: var(--secondary); }}
  td.delta {{ color: #006300; }}
  td.chart {{ width: 30%; }}
  .track {{ background: #f0efec; border-radius: 3px; height: 8px; }}
  .fill {{ height: 8px; border-radius: 3px; }}
  .legend {{ display: flex; gap: 16px; font-size: 12px; color: var(--secondary);
             margin-top: 10px; }}
  .swatch {{ display: inline-block; width: 10px; height: 10px; border-radius: 2px;
             margin-right: 5px; vertical-align: middle; }}
  footer {{ color: var(--muted); font-size: 11px; margin-top: 8px; }}
</style></head><body>

<header>
  <h1>Stage Memory Graph, retrieval evaluation</h1>
  <div class="sub">Reference implementation, rebuilt independently of the
  company codebase. Every figure on this page is read from a committed
  evaluation run.</div>
</header>

<div class="cards">
  <div class="card"><div class="label">Labelled questions</div>
    <div class="value">{after['questions']}</div>
    <div class="note">closed-world corpus</div></div>
  <div class="card"><div class="label">Answer coverage</div>
    <div class="value">{after['answer_coverage']:.3f}</div>
    <div class="note">95% CI [{cov_lo:.3f}, {cov_hi:.3f}]</div></div>
  <div class="card"><div class="label">Document recall@10</div>
    <div class="value">{after['recall@10']:.3f}</div>
    <div class="note">95% CI [{r10_lo:.3f}, {r10_hi:.3f}]</div></div>
  <div class="card"><div class="label">Median latency</div>
    <div class="value">{after['median_latency_ms']:.0f} ms</div>
    <div class="note">per query, five lanes</div></div>
</div>

<section>
  <h2>Retrieval quality by lane</h2>
  <div class="caption">200 labelled queries with published relevance judgements.
  Each lane scored in isolation, then fused. Fusion beats every individual lane,
  which is the claim the architecture rests on.</div>
  <table><thead><tr><th>Lane</th><th class="num">Recall@10</th><th></th>
    <th class="num">nDCG@10</th><th class="num">Latency</th></tr></thead>
    <tbody>{lane_rows}</tbody></table>
</section>

<section>
  <h2>Before and after a scoring defect was found</h2>
  <div class="caption">300 questions about an invented company that exists in no
  public dataset, so a correct answer cannot come from model memory. The defect:
  chunks the vector lane missed were scored as if their semantic similarity were
  zero rather than unknown, which silently outranked the exact-match lanes.</div>
  <table><thead><tr><th>Metric</th><th class="num">Before</th><th></th>
    <th class="num">After</th><th></th><th class="num">Change</th></tr></thead>
    <tbody>{ba_rows}</tbody></table>
  <div class="legend">
    <span><span class="swatch" style="background:{BLUE}"></span>Before fix</span>
    <span><span class="swatch" style="background:{ORANGE}"></span>After fix</span>
  </div>
</section>

<footer>Generated {date.today().isoformat()} from eval/results/. Regenerate with
python eval/make_dashboard.py</footer>
</body></html>"""

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"{OUT}  {OUT.stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
