"""Bulk-download public-domain texts from a Project Gutenberg mirror.

Route A for growing the shareable dataset toward multi-GB without hammering the
rate-limited main site: the pglaf/aleph mirrors serve the same plain text and do
not throttle. Books are streamed sequentially by id, the Gutenberg license
header/footer is stripped, and the bodies are packed into ~50 MB gzip shards
(external_id \t text, one book per line) under the dataset repo's bulk/ dir.

State (last id scanned + shard counter) is kept in bulk/.state.json so each run
resumes where the previous one stopped. This does NOT embed into Postgres - it
only grows the dataset files; the DB keeps its bounded, curated subset.

Usage:
  python scripts/bulk_gutenberg_mirror.py --budget-mb 400 [--start 1] [--end 70000]
"""

import argparse
import gzip
import io
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

WORKERS = 32
BATCH = 64

OUT = Path("C:/Users/jerem/Desktop/smg-dataset-export/books-bulk")
MIRROR = "https://gutenberg.pglaf.org"
SHARD_TARGET = 50 * 1024 * 1024  # ~50 MB gzip per shard


def mirror_dir(book_id: int) -> str:
    s = str(book_id)
    if len(s) == 1:
        return f"0/{s}"
    return "/".join(s[:-1]) + f"/{s}"


def strip_gutenberg(text: str) -> str:
    start = text.find("*** START OF")
    if start != -1:
        start = text.find("\n", start) + 1
    else:
        start = 0
    end = text.find("*** END OF")
    if end == -1:
        end = len(text)
    body = text[start:end].strip()
    # single-line the body so one book == one TSV line
    return re.sub(r"\s+", " ", body)


def load_state() -> dict:
    f = OUT / ".state.json"
    if f.exists():
        return json.loads(f.read_text())
    return {"last_id": 0, "shard": 0, "count": 0}


def save_state(state: dict) -> None:
    (OUT / ".state.json").write_text(json.dumps(state))


def fetch(client: httpx.Client, book_id: int) -> str | None:
    d = mirror_dir(book_id)
    for name in (f"{book_id}-0.txt", f"{book_id}.txt", f"{book_id}-8.txt"):
        try:
            r = client.get(f"{MIRROR}/{d}/{name}")
            if r.status_code == 200 and len(r.text) > 500:
                return r.text
            if r.status_code == 404:
                continue
        except httpx.HTTPError:
            return None
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-mb", type=int, default=400, help="stop after ~this many MB of gzip written")
    ap.add_argument("--start", type=int, default=0, help="override resume id")
    ap.add_argument("--end", type=int, default=70000)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    state = load_state()
    book_id = args.start or (state["last_id"] + 1)
    budget = args.budget_mb * 1024 * 1024
    written = 0

    client = httpx.Client(timeout=30, follow_redirects=True,
                          headers={"User-Agent": "smg-dataset-builder/1.0"})

    buf = io.BytesIO()
    gz = gzip.GzipFile(fileobj=buf, mode="wb")
    shard_books = 0

    def flush_shard() -> None:
        nonlocal buf, gz, shard_books, written
        if shard_books == 0:
            return
        gz.close()
        state["shard"] += 1
        name = OUT / f"bulk-shard-{state['shard']:04d}.tsv.gz"
        data = buf.getvalue()
        name.write_bytes(data)
        written += len(data)
        state["count"] += shard_books
        print(f"shard {state['shard']:04d}: {shard_books} books, "
              f"{len(data)/1e6:.1f} MB (total {state['count']} books, {written/1e6:.0f} MB this run)",
              flush=True)
        save_state(state)
        buf = io.BytesIO()
        gz = gzip.GzipFile(fileobj=buf, mode="wb")
        shard_books = 0

    started = time.time()
    pool = ThreadPoolExecutor(max_workers=WORKERS)
    while book_id <= args.end and written < budget:
        ids = list(range(book_id, min(book_id + BATCH, args.end + 1)))
        results = list(pool.map(lambda i: (i, fetch(client, i)), ids))
        for i, text in results:
            if not text:
                continue
            body = strip_gutenberg(text)
            if len(body) > 200:
                gz.write(f"gutenberg:{i}\t{body}\n".encode("utf-8", "replace"))
                shard_books += 1
        state["last_id"] = ids[-1]
        if buf.tell() >= SHARD_TARGET:
            flush_shard()
        book_id = ids[-1] + 1
        elapsed = time.time() - started
        print(f"  scanned to id {state['last_id']} "
              f"(kept {state['count'] + shard_books}, buffered {buf.tell()/1e6:.0f} MB, "
              f"written {written/1e6:.0f} MB, {elapsed:.0f}s)", flush=True)
    pool.shutdown(wait=False)

    flush_shard()
    save_state(state)
    print(f"done: last_id={state['last_id']} shards={state['shard']} "
          f"total_books={state['count']} wrote {written/1e6:.0f} MB this run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
