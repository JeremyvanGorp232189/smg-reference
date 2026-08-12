"""Finalize the corpus after a bulk load: rebuild every dropped index.

Bulk loading runs without the HNSW and GIN indexes (insert speed); this script
puts the search infrastructure back:

  1. HNSW vector index      via POST /admin/index/rebuild   (the long one)
  2. FTS GIN + trgm GIN     via psql inside the db container
  3. fuzzy-lane vocabulary  via POST /admin/vocabulary/rebuild

Prints FINALIZE DONE as the last line so a watcher can poll the log.

Usage: python scripts/finalize_after_bulk.py
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def psql(sql: str, timeout: int = 7200) -> None:
    # The container is named per environment: smg-reference-db-1 in local dev,
    # smg-db-1 on the deployed stack. Hardcoding one makes the script a no-op
    # on the other, which is where bulk loads actually happen.
    container = os.environ.get("SMG_DB_CONTAINER", "smg-reference-db-1")
    subprocess.run(
        ["docker", "exec", container, "psql", "-U", "smg", "-d", "smg", "-c", sql],
        check=True, timeout=timeout, capture_output=True,
    )


def main() -> int:
    load_env()
    client = httpx.Client(
        base_url=os.environ.get("SMG_API", "http://localhost:8080"),
        headers={"Authorization": f"Bearer {os.environ['ROOT_TOKEN']}", "x-caller": "finalize"},
        timeout=10800,
    )

    t0 = time.time()
    print("1/3 HNSW rebuild...", flush=True)
    r = client.post("/admin/index/rebuild")
    r.raise_for_status()
    print(f"    HNSW klaar in {time.time() - t0:.0f}s", flush=True)

    t1 = time.time()
    print("2/3 GIN indexes...", flush=True)
    psql("SET maintenance_work_mem='1GB'; SET max_parallel_maintenance_workers=4; "
         "CREATE INDEX IF NOT EXISTS chunks_tsv_gin ON chunks USING gin (tsv);")
    print(f"    tsv GIN klaar in {time.time() - t1:.0f}s", flush=True)
    t2 = time.time()
    psql("SET maintenance_work_mem='1GB'; SET max_parallel_maintenance_workers=4; "
         "CREATE INDEX IF NOT EXISTS chunks_content_trgm ON chunks USING gin (content gin_trgm_ops);")
    print(f"    trgm GIN klaar in {time.time() - t2:.0f}s", flush=True)

    t3 = time.time()
    print("3/3 vocabulary rebuild...", flush=True)
    r = client.post("/admin/vocabulary/rebuild")
    r.raise_for_status()
    print(f"    vocabulary: {r.json().get('words', '?')} woorden in {time.time() - t3:.0f}s", flush=True)

    print(f"FINALIZE DONE in {time.time() - t0:.0f}s totaal", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
