"""Build and ingest a curated motivational-author subcorpus.

An intentional challenge set: specific, checkable facts about the authors of
well-known motivational / self-help books - names, exact book titles,
publication years, co-authors and core ideas. These are the facts a model
without retrieval tends to blur (wrong year, wrong author, invented sequel),
so they make a clean grounded-vs-parametric comparison.

Writes data/motivation/motivation.subcorpus.tsv (external_id \t text) and, unless
--no-ingest, ingests through the running API (Voyage embeddings, topic
"motivation", external_id prefix "motiv:"). Deterministic ids so re-runs resume.

Usage (API up, ROOT_TOKEN in env):
  python scripts/build_motivation_dataset.py [--batch 50] [--no-ingest]
"""

import argparse
import os
import sys
from pathlib import Path

import httpx

DATA = Path("data") / "motivation"

# (author, [passages]) - each passage is one self-contained, factual snippet.
AUTHORS: list[tuple[str, list[str]]] = [
    ("Dale Carnegie", [
        "Dale Carnegie wrote How to Win Friends and Influence People, first published in 1936. It remains one of the best-selling self-help books of all time, built on principles such as showing genuine interest in others, remembering names, and avoiding criticism.",
        "Dale Carnegie also wrote How to Stop Worrying and Start Living (1948), which distilled his worry-management techniques, including living in 'day-tight compartments' and asking what the worst possible outcome could be.",
    ]),
    ("Napoleon Hill", [
        "Napoleon Hill wrote Think and Grow Rich, published in 1937 during the Great Depression. It was inspired by his study of wealthy individuals and introduced the idea of a 'Definite Chief Aim' and the mastermind principle.",
        "Napoleon Hill co-authored Success Through a Positive Mental Attitude (1959) with insurance magnate W. Clement Stone, coining the phrase PMA for positive mental attitude.",
    ]),
    ("Norman Vincent Peale", [
        "Norman Vincent Peale wrote The Power of Positive Thinking, published in 1952. The book spent 186 weeks on the best-seller lists and popularized affirmations and faith-based optimism for everyday problems.",
    ]),
    ("Stephen R. Covey", [
        "Stephen R. Covey wrote The 7 Habits of Highly Effective People, published in 1989. Its habits include 'Be Proactive', 'Begin with the End in Mind', and 'Put First Things First', organised around a maturity continuum from dependence to interdependence.",
        "Stephen R. Covey later wrote The 8th Habit: From Effectiveness to Greatness (2004), adding 'Find your voice and inspire others to find theirs' to his original seven habits.",
    ]),
    ("Tony Robbins", [
        "Tony Robbins wrote Unlimited Power in 1986 and Awaken the Giant Within in 1991. He popularized techniques drawn from neuro-linguistic programming, state management, and the idea that decisions, not conditions, shape our lives.",
        "Tony Robbins wrote Money: Master the Game (2014), a personal-finance book based on interviews with investors including Ray Dalio and Jack Bogle.",
    ]),
    ("Zig Ziglar", [
        "Zig Ziglar wrote See You at the Top, published in 1975 after being rejected by numerous publishers. He is remembered for the line, 'You can have everything in life you want if you will just help enough other people get what they want.'",
    ]),
    ("Jim Rohn", [
        "Jim Rohn was an American entrepreneur and motivational speaker who mentored Tony Robbins early in his career. He is known for the idea that you are the average of the five people you spend the most time with.",
    ]),
    ("Wayne Dyer", [
        "Wayne Dyer wrote Your Erroneous Zones, published in 1976, one of the best-selling books of all time. He argued that guilt and worry are the most useless of all erroneous zones because they immobilise people in the past or future.",
    ]),
    ("Eckhart Tolle", [
        "Eckhart Tolle wrote The Power of Now, published in 1997, and A New Earth (2005). His central teaching is that presence and disidentification from the thinking mind end psychological suffering.",
    ]),
    ("Rhonda Byrne", [
        "Rhonda Byrne created The Secret in 2006, first as a film and then a book, popularizing the 'law of attraction' - the claim that positive thoughts attract positive outcomes.",
    ]),
    ("Deepak Chopra", [
        "Deepak Chopra wrote The Seven Spiritual Laws of Success, published in 1994. Each 'law', such as the Law of Pure Potentiality and the Law of Giving, is paired with a daily practice.",
    ]),
    ("Robin Sharma", [
        "Robin Sharma wrote The Monk Who Sold His Ferrari, published in 1997, a fable about a burned-out lawyer named Julian Mantle who seeks meaning in the Himalayas. Sharma later wrote The 5 AM Club (2018).",
    ]),
    ("Brene Brown", [
        "Brene Brown wrote Daring Greatly (2012) and The Gifts of Imperfection (2010). A research professor at the University of Houston, she studies shame, vulnerability, and courage, and her TEDx talk on vulnerability is among the most viewed.",
        "Brene Brown wrote Atlas of the Heart (2021), mapping eighty-seven human emotions and experiences, and Dare to Lead (2018) on courageous leadership.",
    ]),
    ("James Clear", [
        "James Clear wrote Atomic Habits, published in 2018. It argues that habits improve one percent at a time and introduces the four laws of behaviour change: make it obvious, attractive, easy, and satisfying.",
    ]),
    ("Mark Manson", [
        "Mark Manson wrote The Subtle Art of Not Giving a F*ck, published in 2016. Its counterintuitive premise is that choosing what to care about, and accepting struggle, matters more than relentless positivity.",
    ]),
    ("Simon Sinek", [
        "Simon Sinek wrote Start With Why, published in 2009, introducing the 'Golden Circle' and the maxim 'people don't buy what you do, they buy why you do it.' He later wrote Leaders Eat Last (2014).",
    ]),
    ("Carol Dweck", [
        "Carol Dweck wrote Mindset: The New Psychology of Success, published in 2006. The Stanford psychologist distinguishes a fixed mindset from a growth mindset, the belief that abilities can be developed through effort.",
    ]),
    ("Angela Duckworth", [
        "Angela Duckworth wrote Grit: The Power of Passion and Perseverance, published in 2016. She defines grit as sustained passion and perseverance toward long-term goals and argues it predicts success better than talent.",
    ]),
    ("David Goggins", [
        "David Goggins wrote Can't Hurt Me, published in 2018, a memoir of transforming from an overweight exterminator into a Navy SEAL and ultramarathoner. He popularized the '40% rule' and 'callousing the mind'.",
    ]),
    ("Mel Robbins", [
        "Mel Robbins wrote The 5 Second Rule, published in 2017. The rule says that counting backward 5-4-3-2-1 and moving interrupts hesitation before the brain talks you out of action.",
    ]),
    ("Ryan Holiday", [
        "Ryan Holiday wrote The Obstacle Is the Way (2014) and Ego Is the Enemy (2016), applying Stoic philosophy to modern life. His 'stillness' trilogy concludes with Stillness Is the Key (2019).",
    ]),
    ("Jen Sincero", [
        "Jen Sincero wrote You Are a Badass, published in 2013, subtitled 'How to Stop Doubting Your Greatness and Start Living an Awesome Life', followed by You Are a Badass at Making Money (2017).",
    ]),
    ("Rachel Hollis", [
        "Rachel Hollis wrote Girl, Wash Your Face, published in 2018, and its sequel Girl, Stop Apologizing (2019), aimed at women confronting self-limiting beliefs.",
    ]),
    ("Brendon Burchard", [
        "Brendon Burchard wrote High Performance Habits, published in 2017, identifying six habits - clarity, energy, necessity, productivity, influence, and courage - drawn from his coaching research.",
    ]),
    ("Gary Vaynerchuk", [
        "Gary Vaynerchuk wrote Crush It! (2009) and Crushing It! (2018) on building a personal brand through social media and hustle, drawing on his experience growing his family's wine business.",
    ]),
    ("Og Mandino", [
        "Og Mandino wrote The Greatest Salesman in the World, published in 1968, a parable structured around ten ancient scrolls, each teaching a principle to be read aloud for thirty days.",
    ]),
    ("Maxwell Maltz", [
        "Maxwell Maltz, a plastic surgeon, wrote Psycho-Cybernetics, published in 1960. It linked self-image to success and popularized the widely misquoted idea that habits take about twenty-one days to form.",
    ]),
    ("John C. Maxwell", [
        "John C. Maxwell wrote The 21 Irrefutable Laws of Leadership, published in 1998, including the Law of the Lid and the Law of Process. He is one of the most prolific authors on leadership.",
    ]),
    ("Don Miguel Ruiz", [
        "Don Miguel Ruiz wrote The Four Agreements, published in 1997, drawing on Toltec wisdom: be impeccable with your word, don't take anything personally, don't make assumptions, and always do your best.",
    ]),
    ("Viktor Frankl", [
        "Viktor Frankl wrote Man's Search for Meaning, published in 1946, part memoir of Nazi concentration camps and part introduction to logotherapy, the school of thought that meaning is the primary human drive.",
    ]),
    ("Louise Hay", [
        "Louise Hay wrote You Can Heal Your Life, published in 1984, linking physical ailments to mental patterns and popularizing mirror-work affirmations. She founded the publisher Hay House.",
    ]),
    ("Susan Jeffers", [
        "Susan Jeffers wrote Feel the Fear and Do It Anyway, published in 1987, arguing that fear never fully disappears, so the task is to act despite it rather than wait for confidence.",
    ]),
    ("Paulo Coelho", [
        "Paulo Coelho wrote The Alchemist, first published in Portuguese in 1988. The fable follows the shepherd Santiago pursuing his 'Personal Legend' and is one of the best-selling books in history.",
    ]),
    ("Shad Helmstetter", [
        "Shad Helmstetter wrote What to Say When You Talk to Your Self, published in 1986, a foundational text on self-talk and reprogramming negative internal scripts.",
    ]),
]


def load_env(path: str = ".env") -> None:
    env_file = Path(path)
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def build() -> list[tuple[str, str]]:
    """Deterministic (external_id, text) list."""
    rows: list[tuple[str, str]] = []
    for idx, (author, passages) in enumerate(AUTHORS):
        for pnum, text in enumerate(passages):
            eid = f"{idx:03d}-{pnum}"
            rows.append((eid, " ".join(text.split())))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=50)
    parser.add_argument("--no-ingest", action="store_true")
    parser.add_argument("--api", default=os.environ.get("SMG_API", "http://localhost:8080"))
    args = parser.parse_args()

    load_env()
    rows = build()
    DATA.mkdir(parents=True, exist_ok=True)
    tsv = DATA / "motivation.subcorpus.tsv"
    with open(tsv, "w", encoding="utf-8") as f:
        for eid, text in rows:
            f.write(f"motiv:{eid}\t{text}\n")
    print(f"built {len(rows)} passages across {len(AUTHORS)} authors -> {tsv}")

    if args.no_ingest:
        return 0

    token = os.environ.get("ROOT_TOKEN")
    if not token:
        print("ROOT_TOKEN not set", file=sys.stderr)
        return 1

    client = httpx.Client(
        base_url=args.api,
        headers={"Authorization": f"Bearer {token}", "x-caller": "build_motivation"},
        timeout=300,
    )
    docs = [
        {
            "filename": f"motivation/{eid}.txt",
            "content": text,
            "topic": "motivation",
            "external_id": f"motiv:{eid}",
        }
        for eid, text in rows
    ]
    for i in range(0, len(docs), args.batch):
        batch = docs[i : i + args.batch]
        client.post("/ingest/batch", json={"documents": batch}).raise_for_status()
        print(f"ingested {min(i + args.batch, len(docs))}/{len(docs)}", flush=True)

    print("rebuilding fuzzy-lane vocabulary...")
    vocab = client.post("/admin/vocabulary/rebuild", timeout=900)
    vocab.raise_for_status()
    print(f"vocabulary: {vocab.json().get('words', '?')} words")
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
