"""Ingest the Ostraveen synthetic corpus through the API.

The corpus is many small documents rather than a few large ones, so this
batches aggressively: one embedding call covers a whole batch, which is where
nearly all the wall-clock time goes.

Resume is free. The set of already-ingested external ids is read from the API
before starting, and the file list is rebuilt on every run rather than cached,
so a restart after a partial run picks up exactly what is missing.

Usage:
  python scripts/ingest_ostraveen.py --dir data/ostraveen [--lane 0 --lanes 2]
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import httpx

TOPIC = "ostraveen"
PREFIX = "ostraveen:"


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data/ostraveen")
    ap.add_argument("--batch", type=int, default=64,
                    help="documents per /ingest/batch call")
    ap.add_argument("--lane", type=int, default=0)
    ap.add_argument("--lanes", type=int, default=1)
    ap.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    ap.add_argument("--drop-index", action="store_true",
                    help="drop the vector index first; rebuild it afterwards yourself")
    ap.add_argument("--force", action="store_true",
                    help="resend documents that are already stored, so the API "
                         "re-chunks them (needed after a chunker change)")
    args = ap.parse_args()

    load_env()
    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "ingest_ostraveen"},
        timeout=1800,
    )

    root = Path(args.dir)
    if not root.exists():
        print(f"corpus directory not found: {root}", file=sys.stderr)
        return 1

    # Rebuild the file list every run. A cached listing goes stale the moment
    # the corpus is regenerated, and silently skips the new documents.
    files = sorted(p for p in root.rglob("*.md") if not p.name.startswith("_"))
    if not files:
        print(f"no markdown files under {root}", file=sys.stderr)
        return 1

    if args.force:
        # The API skips re-chunking when the stored hash matches, so forcing a
        # resend is only useful together with a change that alters that hash.
        done: set[str] = set()
        print("force: resending every document", flush=True)
    else:
        resp = client.get("/admin/external-ids", params={"prefix": PREFIX})
        resp.raise_for_status()
        done = {eid.split(":", 1)[1] for eid in resp.json()["external_ids"]}
    print(f"lane {args.lane}: {len(files)} files on disk, {len(done)} already ingested",
          flush=True)

    if args.drop_index:
        client.post("/admin/index/drop").raise_for_status()
        print("vector index dropped; rebuild it after ingest", flush=True)

    def flush(batch: list[dict]) -> int:
        if not batch:
            return 0
        for attempt in range(6):
            # A run of this length outlives connections: the API gets restarted,
            # a tunnel drops, a proxy times out. Those surface as transport
            # errors rather than status codes, and are worth the same retry.
            try:
                r = client.post("/ingest/batch", json={"documents": batch})
            except httpx.TransportError as exc:
                print(f"  connection lost ({exc.__class__.__name__}), "
                      f"retry {attempt + 1}/6", flush=True)
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code < 400:
                return len(batch)
            # A 4xx is a bad request or bad credentials. Retrying cannot fix
            # either, and burying it under six retries hides the real cause.
            if 400 <= r.status_code < 500:
                raise SystemExit(
                    f"ingest rejected with HTTP {r.status_code}: {r.text[:400]}"
                )
            print(f"  HTTP {r.status_code}, retry {attempt + 1}/6: {r.text[:200]}",
                  flush=True)
            time.sleep(5 * (attempt + 1))
        raise SystemExit(
            f"ingest failed after 6 attempts, last status {r.status_code}: {r.text[:400]}"
        )

    started = time.time()
    sent = 0
    skipped = 0
    pending: list[dict] = []

    for idx, f in enumerate(files):
        if idx % args.lanes != args.lane:
            continue
        rel = f.relative_to(root).as_posix()
        if rel in done:
            skipped += 1
            continue
        pending.append({
            "filename": rel,
            "content": f.read_text(encoding="utf-8", errors="replace"),
            "topic": TOPIC,
            "external_id": f"{PREFIX}{rel}",
        })
        if len(pending) >= args.batch:
            sent += flush(pending)
            pending = []
            elapsed = max(time.time() - started, 1e-6)
            print(f"lane {args.lane}: {sent} sent, {skipped} skipped, "
                  f"{sent / elapsed:.1f} docs/s", flush=True)

    sent += flush(pending)
    elapsed = max(time.time() - started, 1e-6)
    print(f"lane {args.lane} done: {sent} ingested, {skipped} already present, "
          f"{elapsed / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
