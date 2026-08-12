"""Download the MS MARCO passage-ranking dataset into data/.

Why MS MARCO: it is the corpus behind the papers the report cites (Thakur et
al., 2021 BEIR; Karpukhin et al., 2020), it is large (8.8M passages, ~2.9 GB of
text), and it ships real relevance judgements (qrels) - so retrieval quality
can be measured instead of asserted.

Files:
  collection.tar.gz     8,841,823 passages, tsv: pid \t text        (~1.0 GB gz)
  queries.tar.gz        dev/train/eval query sets                    (~19 MB gz)
  qrels.dev.small.tsv   relevance judgements for 6,980 dev queries

Usage:
  python scripts/download_dataset.py [--data-dir data]
"""

import argparse
import sys
import tarfile
import urllib.request
from pathlib import Path

BASE = "https://msmarco.z22.web.core.windows.net/msmarcoranking"
FILES = {
    "collection.tar.gz": f"{BASE}/collection.tar.gz",
    "queries.tar.gz": f"{BASE}/queries.tar.gz",
    "qrels.dev.small.tsv": f"{BASE}/qrels.dev.small.tsv",
}


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"skip (exists): {dest.name}")
        return
    print(f"downloading {url} -> {dest}")
    tmp = dest.with_suffix(dest.suffix + ".part")

    def report(blocks: int, block_size: int, total: int) -> None:
        done = blocks * block_size
        if total > 0 and blocks % 2000 == 0:
            pct = min(100, done * 100 // total)
            print(f"  {pct:3d}%  {done / 1e6:9.1f} MB / {total / 1e6:.1f} MB", flush=True)

    urllib.request.urlretrieve(url, tmp, reporthook=report)  # noqa: S310 - fixed https URLs
    tmp.rename(dest)
    print(f"done: {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")


def extract(archive: Path, data_dir: Path) -> None:
    marker = data_dir / f".extracted-{archive.stem}"
    if marker.exists():
        print(f"skip (extracted): {archive.name}")
        return
    print(f"extracting {archive.name}")
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(data_dir, filter="data")
    marker.touch()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    for name, url in FILES.items():
        download(url, data_dir / name)
    for archive in ("collection.tar.gz", "queries.tar.gz"):
        extract(data_dir / archive, data_dir)

    collection = data_dir / "collection.tsv"
    if collection.exists():
        print(f"collection.tsv: {collection.stat().st_size / 1e9:.2f} GB")
    print("dataset ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
