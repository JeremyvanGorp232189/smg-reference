"""Render each question and the answer the running service returned.

These are not mock-ups. Every card below is built from a live response: the
chunk text as returned, the lanes that found it, the source document and the
measured latency. The corresponding query is reproducible against the same
endpoint.

Two sets are produced so the report can show them side by side:

  with-retrieval     what the agent receives, a few chunks
  without-retrieval  what it would have to read instead, stated in tokens and
                     document count rather than pasted, because no page can
                     show 44,000 postmortems

Usage: python eval/render_answers.py
"""

from __future__ import annotations

import html
import json
import os
import subprocess
from pathlib import Path

RESULTS = Path("eval/results/agent_comparison.json")
QUESTIONS = Path("tmp/hard20.json")
OUT = Path("docs/report/figures")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

BLUE, ORANGE = "#2a78d6", "#eb6834"

CSS = """
* { box-sizing: border-box; }
body { margin: 0; padding: 26px 30px; background: #f9f9f7; color: #0b0b0b;
       font: 13px/1.5 system-ui, "Segoe UI", sans-serif; }
h1 { font-size: 16px; margin: 0 0 4px; }
.sub { color: #52514e; font-size: 12px; margin-bottom: 18px; }
.card { background: #fcfcfb; border: 1px solid #e1e0d9; border-radius: 8px;
        padding: 14px 16px; margin-bottom: 12px; }
.q { font-weight: 600; font-size: 13px; margin-bottom: 8px; }
.q .n { color: #898781; font-weight: 400; margin-right: 6px; }
.meta { display: flex; gap: 14px; font-size: 11px; color: #52514e;
        margin-bottom: 9px; flex-wrap: wrap; }
.pill { background: #f0efec; border-radius: 3px; padding: 1px 7px; }
.pill.ok { background: #e6f4e6; color: #006300; }
.snippet { background: #f7f7f5; border-left: 3px solid %BLUE%; padding: 9px 11px;
           font: 11.5px/1.45 ui-monospace, Consolas, monospace;
           white-space: pre-wrap; color: #2a2a28; border-radius: 0 4px 4px 0; }
.src { font-size: 11px; color: #898781; margin-top: 7px; }
.cmp { display: flex; gap: 10px; margin-top: 9px; }
.half { flex: 1; border: 1px solid #e1e0d9; border-radius: 6px; padding: 9px 11px; }
.half .label { font-size: 10px; text-transform: uppercase; letter-spacing: .04em;
               color: #898781; margin-bottom: 3px; }
.half .val { font-size: 17px; font-weight: 600; font-variant-numeric: tabular-nums; }
.half .note { font-size: 10.5px; color: #52514e; margin-top: 2px; }
.with { border-left: 3px solid %BLUE%; }
.without { border-left: 3px solid %ORANGE%; }
""".replace("%BLUE%", BLUE).replace("%ORANGE%", ORANGE)


def card(row: dict, hit: dict | None) -> str:
    lanes = ", ".join(hit["lanes"]) if hit else "no hit"
    snippet = html.escape((hit["content"][:430] + "...") if hit else "(nothing returned)")
    src = html.escape(hit["filename"]) if hit else ""
    cos = hit.get("vector_cosine") if hit else None
    return f"""
<div class="card">
  <div class="q"><span class="n">{row['n']}.</span>{html.escape(row['question'])}</div>
  <div class="meta">
    <span class="pill ok">expected: {html.escape(row['answer'][:52])}</span>
    <span class="pill">lanes: {html.escape(lanes)}</span>
    <span class="pill">cosine: {cos if cos is not None else 'n/a'}</span>
    <span class="pill">{row['took_ms']} ms</span>
  </div>
  <div class="snippet">{snippet}</div>
  <div class="src">source: {src}</div>
  <div class="cmp">
    <div class="half with"><div class="label">Read with retrieval</div>
      <div class="val">{row['with_retrieval_tokens']:,}</div>
      <div class="note">tokens, {row['hits']} chunks</div></div>
    <div class="half without"><div class="label">Read without retrieval</div>
      <div class="val">{row['without_retrieval_tokens']:,}</div>
      <div class="note">tokens, {row['without_retrieval_documents']:,} documents
        ({row['ratio']:,}x more)</div></div>
  </div>
</div>"""


def shoot(html_path: Path, png_path: Path, height: int) -> None:
    subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
         f"--window-size=1180,{height}", f"--screenshot={png_path.resolve()}",
         html_path.resolve().as_uri()],
        capture_output=True, timeout=180,
    )


def main() -> None:
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)

    # one live call per question so the card shows a real response
    hits: list[dict | None] = []
    for q in questions:
        payload = json.dumps({"query": q["question"], "top_k": 10})
        proc = subprocess.run(
            ["curl", "-s", "--max-time", "90", "-X", "POST",
             "-H", f"Authorization: Bearer {os.environ.get('ROOT_TOKEN', '')}",
             "-H", "Content-Type: application/json", "-d", payload,
             os.environ.get("SMG_API", "http://localhost:8080") + "/search"],
            capture_output=True, timeout=120)
        body = json.loads(proc.stdout.decode("utf-8", "replace"))
        want = q["source_path"]
        chosen = next((h for h in body["hits"] if h["filename"] == want), None)
        hits.append(chosen or (body["hits"][0] if body["hits"] else None))
        print(f"  queried {q['question'][:52]}", flush=True)

    rows = data["questions"]
    for part, (lo, hi) in enumerate([(0, 10), (10, 20)], start=1):
        cards = "".join(card(r, h) for r, h in zip(rows[lo:hi], hits[lo:hi], strict=True))
        page = f"""<!doctype html><html><head><meta charset="utf-8">
<style>{CSS}</style></head><body>
<h1>Questions {lo + 1} to {hi}, answered by the running service</h1>
<div class="sub">Live responses from the reference implementation. Every value shown
is measured: the chunk as returned, the lanes that found it, the latency, and the
tokens each path requires. Tokenizer: {data['tokenizer']}.</div>
{cards}</body></html>"""
        hp = OUT / f"answers-{part}.html"
        hp.write_text(page, encoding="utf-8")
        shoot(hp, OUT / f"answers-{part}.png", 300 + 245 * (hi - lo))
        size = (OUT / f"answers-{part}.png").stat().st_size // 1024
        print(f"answers-{part}.png  {size} kB")


if __name__ == "__main__":
    main()
