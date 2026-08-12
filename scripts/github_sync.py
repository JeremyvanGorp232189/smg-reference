"""Keep the corpus fresh from a git repository, as the original github-sync
Worker did (cron poller over a private repo).

Clones or pulls a repo, walks documentation files, and ingests only files
whose content hash changed since the last run. Designed for cron:

  */15 * * * *  cd /opt/smg && python scripts/github_sync.py --repo <url>

State lives in data/github-sync/state.json (path -> sha256), so unchanged
files cost nothing. external_id is stable per path, so re-ingest replaces the
document instead of duplicating it.

Usage:
  python scripts/github_sync.py --repo https://github.com/org/docs [--topic docs]
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx

SYNC_ROOT = Path("data/github-sync")
EXTENSIONS = {".md", ".markdown", ".txt", ".rst"}
BATCH = 50


def run_git(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(["git", *args], check=True, cwd=cwd, capture_output=True)  # noqa: S603,S607


def clone_or_pull(repo: str) -> Path:
    name = repo.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
    checkout = SYNC_ROOT / name
    if checkout.exists():
        run_git("pull", "--ff-only", cwd=checkout)
    else:
        SYNC_ROOT.mkdir(parents=True, exist_ok=True)
        run_git("clone", "--depth", "1", repo, str(checkout))
    return checkout


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, help="git URL (token-in-URL for private repos)")
    parser.add_argument("--topic", default="github")
    parser.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = parser.parse_args()

    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    checkout = clone_or_pull(args.repo)
    repo_name = checkout.name

    state_path = SYNC_ROOT / "state.json"
    state: dict[str, str] = (
        json.loads(state_path.read_text()) if state_path.exists() else {}
    )

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "github_sync"},
        timeout=300,
    )

    pending: list[dict] = []
    synced = 0

    def flush() -> None:
        nonlocal pending
        if pending:
            client.post("/ingest/batch", json={"documents": pending}).raise_for_status()
            pending = []

    for path in sorted(checkout.rglob("*")):
        if path.suffix.lower() not in EXTENSIONS or not path.is_file():
            continue
        rel = path.relative_to(checkout).as_posix()
        content = path.read_text(encoding="utf-8", errors="replace")
        digest = hashlib.sha256(content.encode()).hexdigest()
        key = f"{repo_name}:{rel}"
        if state.get(key) == digest or not content.strip():
            continue
        pending.append(
            {
                "filename": rel,
                "content": content,
                "topic": args.topic,
                "external_id": f"github:{key}",
            }
        )
        state[key] = digest
        synced += 1
        if len(pending) >= BATCH:
            flush()
    flush()

    state_path.write_text(json.dumps(state, indent=0, sort_keys=True))
    print(f"synced {synced} changed files from {repo_name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
