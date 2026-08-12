"""Run the ten hard Ostraveen questions against the running service.

This is the machine-checked counterpart to the agent comparison. The agent runs
show what a model does with the retrieved text; this shows what retrieval itself
returned, with no model in between and nothing to interpret.

Two things are reported per question, because they fail independently:

  rank            position of the document that holds the fact, or None
  answer present  whether the answer string actually appears in the returned
                  text

The second is the stricter one. A retriever can rank the right document first
and still return a window that omits the sentence carrying the fact, in which
case a model reading those chunks cannot answer. Reporting only rank hides that.

Usage:
  python scripts/check_hard10.py                       # localhost:8080
  python scripts/check_hard10.py --api https://<tunnel>
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

QUESTIONS = Path("eval/goldset/hard10.json")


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
    """Same normalisation as the full evaluation, so the numbers are comparable."""
    return text.lower().replace(".", "").replace(",", "").replace("eur ", "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--out", default="", help="write results json here")
    args = ap.parse_args()

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set (put it in .env or the environment)", file=sys.stderr)
        return 1

    if not QUESTIONS.exists():
        print(f"question set not found: {QUESTIONS}", file=sys.stderr)
        return 1

    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "check_hard10"},
        timeout=120,
    )

    def search(question: str) -> dict:
        """One query, retried through a dropped connection.

        A tunnel drops, a container restarts, a proxy times out. Those arrive as
        transport errors rather than status codes, and losing the run to one of
        them wastes every query before it.
        """
        for attempt in range(5):
            try:
                resp = client.post("/search", json={
                    "query": question, "top_k": args.top_k,
                })
            except httpx.TransportError as exc:
                print(f"  connection lost ({exc.__class__.__name__}), "
                      f"retry {attempt + 1}/5", flush=True)
                time.sleep(3 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        raise SystemExit("search failed after 5 attempts, giving up")

    rows = []
    print(f"api: {args.api}\n")
    for n, item in enumerate(items, 1):
        payload = search(item["question"])
        hits = payload["hits"]

        want = item["source_path"]
        ranks = [i for i, h in enumerate(hits, 1) if h["filename"] == want]
        rank = ranks[0] if ranks else None

        answer = normalise(item["answer"])
        blob = normalise(" ".join(h["content"] for h in hits))
        covered = answer in blob
        took = payload["took_ms"]

        # An agent does not stop at one query. When the sentence-shaped query
        # returns nothing useful it reduces the question to the entity it names
        # and asks again. That second query is the whole difference between the
        # single-shot number and what an agent achieves, so it is measured here
        # rather than left as an explanation.
        followup = None
        if not covered and item.get("followup_query"):
            second = search(item["followup_query"])
            took += second["took_ms"]
            blob2 = normalise(" ".join(h["content"] for h in second["hits"]))
            followup = {
                "query": item["followup_query"],
                "answer_present": answer in blob2,
                "took_ms": second["took_ms"],
            }
            covered = covered or followup["answer_present"]

        rows.append({
            "n": n,
            "question": item["question"],
            "answer": item["answer"],
            "rank": rank,
            "answer_present_first_query": answer in normalise(
                " ".join(h["content"] for h in hits)),
            "answer_present_after_followup": covered,
            "followup": followup,
            "took_ms": took,
            "lookalikes": item.get("lookalikes"),
        })
        mark = "FOUND " if rows[-1]["answer_present_first_query"] else (
            "2nd   " if covered else "missed")
        print(f"{n:2d}. rank={str(rank):>4s}  answer={mark}  "
              f"{took:>5d} ms  {item['question'][:52]}", flush=True)

    found = sum(1 for r in rows if r["rank"] is not None)
    first = sum(1 for r in rows if r["answer_present_first_query"])
    after = sum(1 for r in rows if r["answer_present_after_followup"])
    latencies = sorted(r["took_ms"] for r in rows)

    print(f"\ndocument found            : {found}/10")
    print(f"answer, one query          : {first}/10")
    print(f"answer, agent reformulates : {after}/10")
    print(f"median latency             : {latencies[len(latencies) // 2]} ms")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "api": args.api,
            "top_k": args.top_k,
            "document_found": found,
            "answer_present_one_query": first,
            "answer_present_after_followup": after,
            "median_latency_ms": latencies[len(latencies) // 2],
            "questions": rows,
        }, indent=2), encoding="utf-8")
        print(f"wrote {args.out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
