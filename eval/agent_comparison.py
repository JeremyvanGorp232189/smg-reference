"""Measure what retrieval costs against what answering without it costs.

The question is how many tokens an agent must read to answer a question about
the corpus. Two paths:

  with retrieval     the agent asks, receives a handful of chunks, and reads
                     only those
  without retrieval  the agent has no index, so the documents have to be in its
                     context; the floor is every document that could plausibly
                     hold the answer

No language model is called. Both sides are counted with the same tokenizer, so
the comparison is arithmetic rather than an estimate, and it reproduces exactly.

The without-retrieval figure is deliberately generous to that side: it counts
only documents of the same type as the answer, not the whole corpus. Asking
about one postmortem among 44,000 really would mean reading all 44,000, but
quoting the whole corpus would overstate the case.

Usage: python eval/agent_comparison.py
"""

from __future__ import annotations

import json
import os
import subprocess
from collections import defaultdict
from pathlib import Path

import tiktoken

CORPUS = Path("data/ostraveen")
QUESTIONS = Path("tmp/hard20.json")
OUT = Path("eval/results/agent_comparison.json")

TOKEN = os.environ.get("ROOT_TOKEN", "")
URL = os.environ.get("SMG_API", "http://localhost:8080")

ENC = tiktoken.get_encoding("cl100k_base")


def tokens(text: str) -> int:
    return len(ENC.encode(text, disallowed_special=()))


def search(question: str, top_k: int = 10) -> dict:
    payload = json.dumps({"query": question, "top_k": top_k})
    result = subprocess.run(
        ["curl", "-s", "--max-time", "90", "-X", "POST",
         "-H", f"Authorization: Bearer {TOKEN}",
         "-H", "Content-Type: application/json",
         "-d", payload, f"{URL}/search"],
        capture_output=True, timeout=120,
    )
    return json.loads(result.stdout.decode("utf-8", "replace"))


def corpus_token_cost() -> dict[str, int]:
    """Tokens per document type, which is what a context-stuffed agent reads."""
    manifest = [
        json.loads(line)
        for line in (CORPUS / "_manifest.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    per_type: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)
    for entry in manifest:
        kind = entry["key"].split(":")[0]
        counts[kind] += 1
        per_type[kind] += tokens((CORPUS / entry["path"]).read_text(encoding="utf-8"))
    return {"tokens": dict(per_type), "documents": dict(counts)}


def main() -> None:
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    print("counting the corpus, this reads every document once ...", flush=True)
    corpus = corpus_token_cost()
    total_tokens = sum(corpus["tokens"].values())
    total_docs = sum(corpus["documents"].values())
    print(f"corpus: {total_docs:,} documents, {total_tokens:,} tokens\n", flush=True)

    rows = []
    for i, q in enumerate(questions, 1):
        payload = search(q["question"])
        hits = payload["hits"]
        returned = "\n\n".join(h["content"] for h in hits)
        with_tokens = tokens(returned)

        doctype = q["doctype"]
        without_tokens = corpus["tokens"][doctype]
        without_docs = corpus["documents"][doctype]

        rows.append({
            "n": i,
            "question": q["question"],
            "answer": q["answer"],
            "doctype": doctype,
            "with_retrieval_tokens": with_tokens,
            "without_retrieval_tokens": without_tokens,
            "without_retrieval_documents": without_docs,
            "ratio": round(without_tokens / max(with_tokens, 1)),
            "hits": len(hits),
            "took_ms": payload["took_ms"],
        })
        print(f"{i:2d}. {with_tokens:>6,} vs {without_tokens:>10,} tokens "
              f"({rows[-1]['ratio']:,}x)  {q['question'][:44]}", flush=True)

    summary = {
        "corpus_documents": total_docs,
        "corpus_tokens": total_tokens,
        "tokenizer": "cl100k_base",
        "mean_with_retrieval": round(sum(r["with_retrieval_tokens"] for r in rows) / len(rows)),
        "mean_without_retrieval": round(
            sum(r["without_retrieval_tokens"] for r in rows) / len(rows)),
        "median_latency_ms": sorted(r["took_ms"] for r in rows)[len(rows) // 2],
        "questions": rows,
    }
    summary["mean_ratio"] = round(
        summary["mean_without_retrieval"] / max(summary["mean_with_retrieval"], 1))

    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nmean with retrieval    : {summary['mean_with_retrieval']:,} tokens")
    print(f"mean without retrieval : {summary['mean_without_retrieval']:,} tokens")
    print(f"ratio                  : {summary['mean_ratio']:,}x")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
