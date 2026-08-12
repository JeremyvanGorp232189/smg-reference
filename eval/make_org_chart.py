"""Render the organisational chart as a figure.

The first submission drew this as an ASCII diagram. The assignment asks for an
organisational chart with my own position marked, so it is reproduced here as
a rendered figure: same content, same monospace style, generated from this
script so it stays consistent with the document that embeds it.

Usage: python eval/make_org_chart.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path

OUT = Path("docs/report/figures")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
body { margin: 0; padding: 28px 34px; background: #22252a; color: #d6d9de;
       font: 13px/1.45 ui-monospace, Consolas, monospace; width: 590px; }
pre { margin: 0; }
.me { color: #f5c542; font-weight: bold; }
.band { color: #9aa0a8; }
</style></head><body><pre>
                    |      CEO       |
                    |   Rene Moos    |
     ________________________________________________
    |         |           |            |             |
| CFO    | | COO    | | CCO    | | Product Dir. | | B-Securite   |
| Maur.  | | Redou  | | Erica  | | Henk Jan T.  | | Otto Vroegop |
              |         |    |________                  |
        | Property |    |             |            | Koen V. |
        | John V.  |    |             |            | (PO)    |
          | Digital Marketing | | Conversationals |
          | Thomas van M.     | | Sec Ching Yong  |
                                       |
                              | Julia Kuleshova |
                              | PO Chatbot      |

<span class="band">==================  IT / ENGINEERING  ==================</span>

| Manager IT Development |      | Engineering Manager |
| Remco Dekkers          |      | Carlo Palinckx      |
| (Hoofddorp)            |      | (Tilburg)           |
    |______________________________________|
    |        |        |       |       |        |
| Member | | Gym-   | | App   | | Data | | Xurrent | | Tilburg devs    |
| Team   | | Manager| | Team  | | Team | | Team    | | + INTERNS:      |
| Youri  | | Jake   | | Karel | | Ieva | | Niels   | |                 |
    |        |          |                            | <span class="me">* JEREMY (me)</span>   |
|engineers| |Laura   | |Nico    |                    |   Joris         |
|designers| |de Laat | |Martens |                    |   Furat         |
|         | |Jr Dev  | |Architect|                   | + Eloise/Nikos  |
                                                     |   /Panos (sr)   |

<span class="band">==========  CROSS-FUNCTIONAL SERVICE TEAMS  ==========</span>

  | Salesforce CS Team |        | Customer Support Team |
  | Lead: Venkat       |        | Lead: Florence        |
</pre></body></html>"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page = OUT / "org-chart.html"
    png = OUT / "org-chart.png"
    page.write_text(HTML, encoding="utf-8")
    subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
         "--window-size=680,760", f"--screenshot={png.resolve()}",
         page.resolve().as_uri()],
        capture_output=True, timeout=120, check=True,
    )
    print(f"{png}  {png.stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
