"""Convert bulk Gutenberg shards to per-book markdown (idempotent).

Reads every bulk-shard-*.tsv.gz in the dataset repo and writes
Desktop/smg-dataset-md/books-bulk/gutenberg-<id>.md for books that do not
have a file yet. Safe to run repeatedly (cron) while the downloader adds
shards. Bodies get sentence-per-line wrapping for greppability.

Usage: python scripts/shards_to_md.py
"""

import gzip
import re
import sys
from pathlib import Path

SHARDS = Path("C:/Users/jerem/Desktop/smg-dataset-export/books-bulk")
OUT = Path("C:/Users/jerem/Desktop/smg-dataset-md/books-bulk")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    have = {f.stem.split("-", 1)[1] for f in OUT.glob("gutenberg-*.md")}
    new = 0
    for shard in sorted(SHARDS.glob("bulk-shard-*.tsv.gz")):
        with gzip.open(shard, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                eid, _, body = line.rstrip("\n").partition("\t")
                gid = eid.split(":")[1]
                if gid in have or not body.strip():
                    continue
                body = re.sub(r"(?<=[.!?]) (?=[A-Z])", "\n", body)
                (OUT / f"gutenberg-{gid}.md").write_text(
                    f"# Gutenberg book {gid}\nSource: Project Gutenberg #{gid} (bulk)\n\n{body}",
                    encoding="utf-8")
                have.add(gid)
                new += 1
    print(f"{new} nieuwe boeken -> books-bulk/ (totaal {len(have)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
