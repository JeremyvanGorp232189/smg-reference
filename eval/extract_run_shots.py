"""Pull the run screenshots out of the hand-annotated copy.

The two agent runs were documented by hand in a copy of the report: per
question a with-tool and a without-tool screenshot, with the measured duration
typed above each. This extracts those images in document order so the canonical
build can embed them, keeping one script as the single source of the document.

Usage: python eval/extract_run_shots.py
"""

from __future__ import annotations

from pathlib import Path

import docx
from docx.oxml.ns import qn

SRC = Path(r"C:\Users\jerem\Downloads\Placement Portfolio Assignment v2 kopie.docx")
OUT = Path("docs/report/figures/run")

# The five report figures come first in the body; everything after the
# "[ Screenshots 1 to 5 ]" marker is run evidence.
MARKER = "[ Screenshots 1 to 5 ]"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    d = docx.Document(str(SRC))
    inzone = False
    n = 0
    for p in d.paragraphs:
        if p.text.strip().startswith(MARKER):
            inzone = True
        if not inzone:
            continue
        for blip in p._p.findall(".//" + qn("a:blip")):
            rid = blip.get(qn("r:embed"))
            part = d.part.related_parts[rid]
            ext = part.partname.split(".")[-1].lower()
            n += 1
            path = OUT / f"shot-{n:02d}.{ext}"
            path.write_bytes(part.blob)
            print(f"{path.name}  {len(part.blob) // 1024} kB")
    print(f"extracted {n} screenshots")


if __name__ == "__main__":
    main()
