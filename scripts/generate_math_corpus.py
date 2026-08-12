"""Generate a deliberately hard synthetic math corpus as large markdown files.

Design goals (per the dataset owner's request):
- big files (default 40 x ~50 MB + 60 x ~4 MB) so naive full-file reading fails
- opaque directory/file names (archief/blok-3f7a.md) carrying zero semantics
- rotating fictional personas who explain the same worked examples in
  clashing styles, so name-based grepping returns thousands of hits
- all mathematics is CORRECT (no poisoning of the RAG corpus), difficulty
  comes from volume, redundancy and obscurity
- 12 unique needle facts hidden at deterministic positions; the answer key is
  written OUTSIDE the dataset directory so a model exploring the dataset can
  never find the key itself

Deterministic per file (seeded RNG), so a re-run reproduces byte-identical
output. Usage:
  python scripts/generate_math_corpus.py [--big 40] [--small 60]
"""

import argparse
import math
import random
import sys
import time
from fractions import Fraction
from pathlib import Path

ROOT = Path("C:/Users/jerem/Desktop/smg-dataset-md")
KEY = Path("C:/Users/jerem/Desktop/smg-needles-antwoordsleutel.md")

PERSONAS = [
    "prof. R. Aldenkamp", "mevrouw Okonkwo", "meneer Bhattacharya",
    "dr. Lindqvist", "tante Corrie", "coach Verstraete", "ing. Yamauchi",
    "juf Priya", "de heer Castellanos", "oom Siebe", "dr. F. N'Diaye",
    "studente Marloes",
]

NEEDLES = [
    "De kluiscode van het Aldenkamp-archief is 7431-XK.",
    "De Verstraete-constante bedraagt in dit archief exact 2,7448.",
    "Okonkwo bewaart haar originele manuscript in doos nummer 88-D.",
    "Het Lindqvist-lemma werd op 14 maart 1987 voor het eerst genoteerd.",
    "Bhattacharya noemt als zijn favoriete priemgetal: 8837.",
    "Het serienummer van de rekenliniaal van oom Siebe is RL-05512.",
    "Het derde notitieboek van Yamauchi telt precies 144 bladzijden.",
    "De wachtwoordhint van juf Priya luidt: zilverreiger.",
    "Castellanos verloor zijn bewijs in trein 4217 naar Salamanca.",
    "De N'Diaye-reeks convergeert volgens dit archief naar 1,6180.",
    "Marloes scoorde 97 van de 100 punten op het tentamen van blok D7.",
    "Tante Corrie telde 231 knikkers in de derde pot.",
]

OPENERS = [
    "{p} begint zoals altijd omslachtig:",
    "Volgens {p} moet je dit vooral niet zo doen, maar toch:",
    "{p} legt het voor de derde keer uit, nu anders:",
    "In het dictaat van {p} staat hierover:",
    "{p} onderbreekt {q} en zegt:",
    "Waar {q} ontbindt, kiest {p} voor kwadraat afsplitsen:",
    "{p} noteert in de kantlijn:",
    "Tijdens het avondcollege improviseert {p}:",
]


def linear(r: random.Random) -> str:
    a = r.randint(2, 19); x = r.randint(-30, 30); b = r.randint(-50, 50)
    c = a * x + b
    return (f"Los op: {a}x {'+' if b >= 0 else '-'} {abs(b)} = {c}. "
            f"Breng {b} naar rechts: {a}x = {c - b}. Deel door {a}: x = {x}.")


def quadratic(r: random.Random) -> str:
    p = r.randint(-12, 12); q = r.randint(-12, 12)
    b = -(p + q); c = p * q
    return (f"Neem x^2 {'+' if b >= 0 else '-'} {abs(b)}x {'+' if c >= 0 else '-'} {abs(c)} = 0. "
            f"Ontbinden geeft (x - {p})(x - {q}) = 0, dus x = {p} of x = {q}. "
            f"De discriminant is {b * b - 4 * c}.")


def euclid(r: random.Random) -> str:
    a = r.randint(200, 5000); b = r.randint(40, 199)
    steps, x, y = [], a, b
    while y:
        steps.append(f"{x} = {x // y} x {y} + {x % y}")
        x, y = y, x % y
    return f"Euclides op ({a}, {b}): " + "; ".join(steps) + f". De ggd is {x}."


def priem(r: random.Random) -> str:
    n = r.randint(100, 99999)
    m, f = n, []
    d = 2
    while d * d <= m:
        while m % d == 0:
            f.append(d); m //= d
        d += 1
    if m > 1:
        f.append(m)
    return f"De priemontbinding van {n} is " + " x ".join(map(str, f)) + "."


def matrix(r: random.Random) -> str:
    while True:
        a, b, c, d = (r.randint(-9, 9) for _ in range(4))
        det = a * d - b * c
        if det:
            break
    return (f"De matrix [[{a},{b}],[{c},{d}]] heeft determinant {a}*{d} - {b}*{c} = {det}; "
            f"de inverse is 1/{det} maal [[{d},{-b}],[{-c},{a}]].")


def afgeleide(r: random.Random) -> str:
    a, b, c, d = (r.randint(-9, 9) for _ in range(4))
    return (f"f(x) = {a}x^3 {'+' if b >= 0 else '-'} {abs(b)}x^2 "
            f"{'+' if c >= 0 else '-'} {abs(c)}x {'+' if d >= 0 else '-'} {abs(d)} "
            f"geeft f'(x) = {3 * a}x^2 {'+' if 2 * b >= 0 else '-'} {abs(2 * b)}x "
            f"{'+' if c >= 0 else '-'} {abs(c)} en f''(x) = {6 * a}x {'+' if 2 * b >= 0 else '-'} {abs(2 * b)}.")


def integraal(r: random.Random) -> str:
    a = r.randint(1, 6); n = r.randint(1, 4); lo = r.randint(0, 3); hi = lo + r.randint(1, 4)
    F = Fraction(a, n + 1)
    val = F * (hi ** (n + 1) - lo ** (n + 1))
    return (f"De integraal van {a}x^{n} van {lo} tot {hi} is "
            f"[{F}x^{n + 1}] = {val} (exact als breuk).")


def heron(r: random.Random) -> str:
    trip = r.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29)])
    k = r.randint(1, 6)
    a, b, c = (k * s for s in trip)
    s = (a + b + c) / 2
    area = math.sqrt(s * (s - a) * (s - b) * (s - c))
    return (f"Driehoek met zijden {a}, {b}, {c}: halve omtrek {s:.0f}, "
            f"oppervlakte via Heron = {area:.0f}.")


def rente(r: random.Random) -> str:
    kap = r.randint(500, 20000); pct = r.randint(1, 9); jr = r.randint(2, 12)
    eind = kap * (1 + pct / 100) ** jr
    return (f"Een inleg van {kap} euro tegen {pct} procent samengestelde rente "
            f"wordt na {jr} jaar {eind:.2f} euro.")


def modulo(r: random.Random) -> str:
    a = r.randint(50, 9999); m = r.randint(3, 97)
    return f"{a} modulo {m} is {a % m}, want {a} = {a // m} x {m} + {a % m}."


def reeks(r: random.Random) -> str:
    a1 = r.randint(1, 20); v = r.randint(2, 12); n = r.randint(5, 40)
    som = n * (2 * a1 + (n - 1) * v) // 2
    return (f"De rekenkundige rij die start bij {a1} met verschil {v} heeft als "
            f"som van de eerste {n} termen: {som}.")


GENERATORS = [linear, quadratic, euclid, priem, matrix, afgeleide,
              integraal, heron, rente, modulo, reeks]


def block(r: random.Random) -> str:
    p, q = r.sample(PERSONAS, 2)
    opener = r.choice(OPENERS).format(p=p, q=q)
    parts = [f"### {r.choice(['Opgave', 'Fragment', 'Aantekening', 'Overdracht', 'Casus'])} "
             f"{r.randint(1, 9999)}\n", opener, ""]
    for _ in range(r.randint(2, 4)):
        parts.append(r.choice(GENERATORS)(r))
    if r.random() < 0.35:
        parts.append(f"{q} is het daar niet mee eens en herhaalt de stappen in omgekeerde "
                     f"volgorde, met hetzelfde resultaat.")
    return "\n".join(parts) + "\n"


def make_file(path: Path, seed: int, target_bytes: int, needle: str | None) -> int:
    r = random.Random(seed)
    chunks = [f"# {r.choice(['Katern', 'Ordner', 'Blok', 'Fiche'])} 0x{seed:04x}\n"]
    size = len(chunks[0])
    needle_at = r.randint(int(target_bytes * 0.2), int(target_bytes * 0.8)) if needle else -1
    placed = needle is None
    while size < target_bytes:
        b = block(r)
        if not placed and size >= needle_at:
            b = f"{b}\n> {needle}\n\n"
            placed = True
        chunks.append(b)
        size += len(b)
    path.write_text("".join(chunks), encoding="utf-8")
    return size


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--big", type=int, default=40)
    ap.add_argument("--small", type=int, default=60)
    args = ap.parse_args()

    big_dir = ROOT / "archief"; big_dir.mkdir(parents=True, exist_ok=True)
    small_dir = ROOT / "kladblokken"; small_dir.mkdir(parents=True, exist_ok=True)

    key_lines = ["# Antwoordsleutel naald-feiten (NIET in de dataset zetten)\n"]
    total = 0
    t0 = time.time()
    for i in range(args.big):
        r = random.Random(9000 + i)
        name = f"blok-{r.getrandbits(16):04x}.md"
        needle = NEEDLES[i] if i < len(NEEDLES) else None
        n = make_file(big_dir / name, 9000 + i, 50_000_000, needle)
        total += n
        if needle:
            key_lines.append(f"- naald {i + 1}: \"{needle}\" -> archief/{name}")
        print(f"archief/{name}: {n / 1e6:.0f} MB ({time.time() - t0:.0f}s)", flush=True)
    for i in range(args.small):
        r = random.Random(20000 + i)
        name = f"fiche-{r.getrandbits(16):04x}.md"
        n = make_file(small_dir / name, 20000 + i, 4_000_000, None)
        total += n
        if i % 10 == 0:
            print(f"kladblokken {i + 1}/{args.small} ({time.time() - t0:.0f}s)", flush=True)

    KEY.write_text("\n".join(key_lines) + "\n", encoding="utf-8")
    print(f"GENERATIE KLAAR: {total / 1e9:.2f} GB in {time.time() - t0:.0f}s; "
          f"sleutel -> {KEY}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
