"""Ingest bulk Gutenberg shards into Postgres via the API (Voyage embeddings).

Route B companion to bulk_gutenberg_mirror.py: reads the bulk-shard-*.tsv.gz
files (external_id \t single-line body) and pushes every book through
/ingest/batch so it is chunked and embedded. Designed to run detached for hours:

- resumes via tmp/bulk_ingest_state.json (shard filename + line number)
- skips books already in the curated set (external_id gutenberg:<id>) and
  already-ingested bulk books (gutbulk:<id>), so re-runs are free
- splits bodies over the API's 1,000,000-char document cap into parts
- drops the HNSW index once at start (pgvector bulk-load practice); the
  finalize step after the growth target rebuilds HNSW + GIN + vocabulary

Usage (API up, ROOT_TOKEN in .env):
  python scripts/bulk_ingest_books.py [--batch 4] [--max-books N]
"""

import argparse
import gzip
import json
import os
import sys
import time
from pathlib import Path

import httpx

SHARDS = Path("C:/Users/jerem/Desktop/smg-dataset-export/books-bulk")
STATE_DIR = Path("C:/Users/jerem/Desktop/smg-reference/tmp")
PART_LIMIT = 900_000


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def state_file(lane: int) -> Path:
    return STATE_DIR / f"bulk_ingest_state_l{lane}.json"


def load_state(lane: int) -> dict:
    f = state_file(lane)
    if f.exists():
        return json.loads(f.read_text())
    return {"done_shards": [], "current": None, "line": 0, "books": 0}


def save_state(state: dict, lane: int) -> None:
    state_file(lane).write_text(json.dumps(state))


def split_parts(text: str, limit: int = PART_LIMIT) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts = []
    while text:
        if len(text) <= limit:
            parts.append(text)
            break
        cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    return parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=4, help="books per /ingest/batch call")
    ap.add_argument("--max-books", type=int, default=0, help="stop after N books (0 = all)")
    ap.add_argument("--lane", type=int, default=0, help="this worker's lane (0-based)")
    ap.add_argument("--lanes", type=int, default=1, help="total parallel lanes")
    ap.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = ap.parse_args()

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "bulk_ingest_books"},
        timeout=1800,
    )

    # ids already present: curated books keep their gutenberg: prefix, bulk
    # ingests use gutbulk:, so the curated topic/metadata is never overwritten
    skip: set[str] = set()
    for prefix in ("gutenberg:", "gutbulk:"):
        r = client.get("/admin/external-ids", params={"prefix": prefix})
        r.raise_for_status()
        for eid in r.json()["external_ids"]:
            base = eid.split(":", 1)[1].split("-p")[0]
            skip.add(base)
    print(f"{len(skip)} book ids already in the corpus", flush=True)

    client.post("/admin/index/drop").raise_for_status()
    print("HNSW index dropped for bulk load", flush=True)

    state = load_state(args.lane)
    started = time.time()
    ingested = state["books"]

    def flush(batch: list[dict]) -> None:
        if not batch:
            return
        for attempt in range(6):
            r = client.post("/ingest/batch", json={"documents": batch})
            if r.status_code < 400:
                return
            time.sleep(5 * (attempt + 1))
        # batch blijft falen: probeer per doc en sla het gif-doc over
        for doc in batch:
            single = client.post("/ingest/batch", json={"documents": [doc]})
            if single.status_code >= 400:
                print(f"  SKIP gif-doc {doc['external_id']} (status {single.status_code})",
                      flush=True)

    shard_files = sorted(SHARDS.glob("bulk-shard-*.tsv.gz"))
    for shard in shard_files:
        if shard.name in state["done_shards"]:
            continue
        resume_line = state["line"] if state["current"] == shard.name else 0
        state["current"] = shard.name
        pending: list[dict] = []
        with gzip.open(shard, "rt", encoding="utf-8", errors="replace") as f:
            for lineno, line in enumerate(f):
                if lineno % args.lanes != args.lane:
                    continue
                if lineno < resume_line:
                    continue
                eid, _, body = line.rstrip("\n").partition("\t")
                num = eid.split(":", 1)[1]
                if num in skip or not body.strip():
                    continue
                for pi, part in enumerate(split_parts(body)):
                    suffix = f"-p{pi}" if len(body) > PART_LIMIT else ""
                    pending.append({
                        "filename": f"bulk/{num}{suffix}.txt",
                        "content": part,
                        "topic": "bulk",
                        "external_id": f"gutbulk:{num}{suffix}",
                    })
                if len(pending) >= args.batch:
                    flush(pending)
                    pending = []
                ingested += 1
                state["books"] = ingested
                state["line"] = lineno + 1
                if ingested % 20 == 0:
                    save_state(state, args.lane)
                    rate = ingested / max(time.time() - started, 1)
                    print(f"  lane {args.lane}: {ingested} books ({rate:.2f}/s, shard {shard.name})",
                          flush=True)
                if args.max_books and ingested >= args.max_books:
                    flush(pending)
                    save_state(state, args.lane)
                    print(f"max-books reached: {ingested}")
                    return 0
        flush(pending)
        state["done_shards"].append(shard.name)
        state["current"] = None
        state["line"] = 0
        save_state(state, args.lane)
        print(f"shard {shard.name} volledig ingested ({ingested} books totaal)", flush=True)

    save_state(state, args.lane)
    print(f"done: {ingested} books; wachtend op nieuwe shards")
    return 0


if __name__ == "__main__":
    sys.exit(main())
