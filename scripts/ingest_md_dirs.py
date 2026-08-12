"""Ingest markdown directories (synthetic math corpus) via the API with Voyage.

Same lane pattern as bulk_ingest_books.py: round-robin over the sorted file
list by lane, per-lane state file, resume for free, skip already-ingested
external ids. Large files are split into <=900k-char parts (the API caps a
document at 1M chars). Topic "archief" keeps the synthetic corpus separable
from msmarco/motivation/bulk.

Usage:
  python scripts/ingest_md_dirs.py [--lane 0 --lanes 2] [--batch 2]
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

DIRS = [
    Path("C:/Users/jerem/Desktop/smg-dataset-md/archief"),
    Path("C:/Users/jerem/Desktop/smg-dataset-md/kladblokken"),
]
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


def split_parts(text: str, limit: int = PART_LIMIT) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts = []
    while text:
        if len(text) <= limit:
            parts.append(text)
            break
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=2, help="parts per /ingest/batch call")
    ap.add_argument("--lane", type=int, default=0)
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = ap.parse_args()

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1
    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "ingest_md_dirs"},
        timeout=1800,
    )

    done: set[str] = set()
    r = client.get("/admin/external-ids", params={"prefix": "mdmath:"})
    r.raise_for_status()
    for eid in r.json()["external_ids"]:
        done.add(eid.split(":", 1)[1].split("-p")[0])
    print(f"lane {args.lane}: {len(done)} bestanden al ingested", flush=True)

    client.post("/admin/index/drop").raise_for_status()

    def flush(batch: list[dict]) -> None:
        if not batch:
            return
        for attempt in range(6):
            resp = client.post("/ingest/batch", json={"documents": batch})
            if resp.status_code < 400:
                return
            time.sleep(5 * (attempt + 1))
        resp.raise_for_status()

    files = sorted(f for d in DIRS if d.exists() for f in d.glob("*.md"))
    started = time.time()
    ingested = 0
    pending: list[dict] = []
    for idx, f in enumerate(files):
        if idx % args.lanes != args.lane:
            continue
        stem = f"{f.parent.name}--{f.stem}"
        if stem in done:
            continue
        body = f.read_text(encoding="utf-8", errors="replace")
        parts = split_parts(body)
        for pi, part in enumerate(parts):
            suffix = f"-p{pi}" if len(parts) > 1 else ""
            pending.append({
                "filename": f"{f.parent.name}/{f.name}{suffix}",
                "content": part,
                "topic": "archief",
                "external_id": f"mdmath:{stem}{suffix}",
            })
            if len(pending) >= args.batch:
                flush(pending)
                pending = []
        ingested += 1
        rate = ingested / max(time.time() - started, 1)
        print(f"lane {args.lane}: {ingested} bestanden ({f.name}, {len(parts)} delen, "
              f"{rate:.3f}/s)", flush=True)
    flush(pending)
    print(f"lane {args.lane} done: {ingested} bestanden", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
