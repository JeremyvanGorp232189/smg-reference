"""Build the Ostraveen corpus and its golden question set.

Usage:
    python -m synthcorp.build --out data/ostraveen --scale 4

Output layout mirrors how scraped corpora actually arrive: sharded directories
and opaque filenames that carry no semantic signal. A retriever cannot cheat by
reading the path, which is exactly the point.

Two side files are written next to the corpus:
    _manifest.jsonl  filename -> what the document actually is (provenance)
    _goldset.jsonl   question -> answer + the file that supports it

The golden set is derived from the same world objects that produced the
documents, so every answer is ground truth by construction rather than by
someone's judgement after the fact.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from . import docs
from .world import build_world, opaque_name

MESSY_NAMES = [
    "export final", "kopie van document", "untitled", "doc v2 FINAL",
    "notes (1)", "scan 0043", "attachment", "bijlage def", "draft old",
    "wiki dump", "page", "archive copy", "backup 2019",
]


def _filename(r: random.Random, key: str) -> str:
    """Opaque by default, occasionally messy the way real archives are."""
    stem = opaque_name(key)
    if r.random() < 0.12:
        messy = r.choice(MESSY_NAMES).replace(" ", r.choice([" ", "_", "-"]))
        stem = f"{messy}{r.choice(['', ' ' + str(r.randint(1, 99)), '_' + stem[:4]])}"
    return f"{stem}.md"


def collect(scale: int) -> tuple[list[tuple[str, str, str]], list[dict]]:
    """Return (documents, golden questions).

    A document is (key, title_hint, body). The key is stable across runs so
    filenames do not churn between builds.
    """
    w = build_world(scale=scale)
    out: list[tuple[str, str, str]] = []

    # Series attached to one long-lived entity (a team's weekly notes, a
    # system's releases) are capped at a believable span. Growth beyond that
    # comes from more entities, not from a team holding 50 years of meetings.
    span = min(scale, 6)
    rel_span = min(scale, 4)

    def add(key: str, doc: tuple[str, str]) -> None:
        out.append((key, doc[0], doc[1]))

    add("handbook", docs.company_handbook(w))

    for t in w.teams:
        add(f"charter:{t.name}", docs.team_charter(w, t))
        add(f"onboard:{t.name}", docs.onboarding_guide(w, t))
        for wk in range(26 * span):
            add(f"weekly:{t.name}:{wk}", docs.team_weekly(w, t, wk))
        for q in range(8 * span):
            add(f"retro:{t.name}:{q}", docs.team_retro(w, t, q))

    for s in w.systems:
        add(f"sys:{s.name}", docs.system_overview(w, s))
        add(f"runbook:{s.name}", docs.system_runbook(w, s))
        for n in range(10 * rel_span):
            add(f"rel:{s.name}:{n}", docs.release_notes(w, s, n))
        for n in range(3 * rel_span):
            add(f"cap:{s.name}:{n}", docs.capacity_note(w, s, n))

    for inc in w.incidents:
        add(f"pm:{inc.iid}", docs.postmortem(w, inc))

    # The customer count already scales, so per-customer document counts stay
    # fixed. Multiplying both would make account paperwork swamp the corpus.
    for c in w.customers:
        add(f"acct:{c.contract_id}", docs.customer_account(w, c))
        for n in range(6):
            add(f"qbr:{c.contract_id}:{n}", docs.qbr_notes(w, c, n))
        for n in range(5):
            add(f"esc:{c.contract_id}:{n}", docs.support_escalation(w, c, n))

    for p in w.policies:
        add(f"pol:{p.code}", docs.policy_doc(w, p))
    for d in w.decisions:
        add(f"adr:{d.aid}", docs.decision_record(w, d))
    for pr in w.projects:
        add(f"proj:{pr.codename}", docs.project_brief(w, pr))

    for n in range(12 * span):
        add(f"allhands:{n}", docs.allhands_notes(w, n))
    for n in range(40 * scale):
        add(f"audit:{n}", docs.audit_finding(w, n))
    for n in range(30 * scale):
        add(f"vendor:{n}", docs.vendor_assessment(w, n))
    for n in range(20 * scale):
        add(f"budget:{n}", docs.budget_memo(w, n))
    for n in range(40 * scale):
        add(f"interview:{n}", docs.interview_debrief(w, n))
    for n in range(12 * span):
        add(f"news:{n}", docs.newsletter(w, n))

    return out, _goldset(w)


def _goldset(w) -> list[dict]:
    """Questions whose answers exist nowhere but in this corpus."""
    g: list[dict] = []

    def q(question: str, answer: str, key: str, kind: str, hops: int = 1) -> None:
        g.append({
            "question": question, "answer": answer,
            "source_key": key, "kind": kind, "hops": hops,
        })

    for t in w.teams:
        q(f"Who leads the {t.name} team at Ostraveen?", t.lead.name,
          f"charter:{t.name}", "org")
        q(f"Which division does the {t.name} team belong to?", t.division,
          f"charter:{t.name}", "org")
        q(f"What metric is the {t.name} team measured on?", t.metric,
          f"charter:{t.name}", "metric")
        q(f"What is the target for the {t.name} team's headline metric?",
          t.metric_target, f"charter:{t.name}", "metric")
        q(f"Which room does the {t.name} team meet in?", t.room,
          f"charter:{t.name}", "detail")

    for s in w.systems:
        q(f"What does the Ostraveen system {s.name} do?", s.purpose,
          f"sys:{s.name}", "system")
        q(f"Which team owns {s.name}?", s.owner_team, f"sys:{s.name}", "system")
        q(f"What tier is {s.name}?", f"tier {s.tier}", f"sys:{s.name}", "system")
        q(f"What language is {s.name} mainly written in?", s.language,
          f"sys:{s.name}", "detail")
        # two hops: system -> owning team -> that team's lead
        q(f"Who is the team lead responsible for {s.name}?",
          w.team(s.owner_team).lead.name, f"sys:{s.name}", "multihop", hops=2)

    for p in w.policies:
        q(f"Who owns policy {p.code} at Ostraveen?", p.owner.name,
          f"pol:{p.code}", "policy")
        q(f"What is the title of policy {p.code}?", p.title, f"pol:{p.code}", "policy")
        if p.rules:
            label, value = p.rules[0]
            q(f"According to {p.code}, what is the {label.lower()}?", value,
              f"pol:{p.code}", "policy")

    for c in w.customers[:60]:
        q(f"What is the contract identifier for {c.name}?", c.contract_id,
          f"acct:{c.contract_id}", "customer")
        q(f"What is the severity one response time agreed with {c.name}?",
          f"{c.sla_minutes} minutes", f"acct:{c.contract_id}", "customer")
        q(f"Who is the customer success manager for {c.name}?", c.csm.name,
          f"acct:{c.contract_id}", "customer")
        q(f"How many devices does {c.name} have deployed?", str(c.devices),
          f"acct:{c.contract_id}", "customer")

    for inc in w.incidents[:150]:
        q(f"Who was the incident commander for {inc.iid}?", inc.commander.name,
          f"pm:{inc.iid}", "incident")
        q(f"What was the root cause of {inc.iid}?", inc.root_cause,
          f"pm:{inc.iid}", "incident")
        q(f"Which system was affected by {inc.iid}?", inc.system,
          f"pm:{inc.iid}", "incident")
        q(f"What severity was {inc.iid}?", f"severity {inc.severity}",
          f"pm:{inc.iid}", "incident")
        q(f"How long did it take to restore service in {inc.iid}?",
          f"{inc.duration_min} minutes", f"pm:{inc.iid}", "incident")

    for d in w.decisions[:80]:
        q(f"What was decided in {d.aid}?", d.decision, f"adr:{d.aid}", "decision")
        q(f"Which system does {d.aid} concern?", d.system, f"adr:{d.aid}", "decision")
        q(f"What is the status of {d.aid}?", d.status, f"adr:{d.aid}", "decision")

    for pr in w.projects[:60]:
        q(f"What is the approved budget for project {pr.codename}?",
          f"EUR {pr.budget_eur}", f"proj:{pr.codename}", "project")
        q(f"Who is the executive sponsor of project {pr.codename}?",
          pr.sponsor.name, f"proj:{pr.codename}", "project")
        q(f"What is the goal of project {pr.codename}?", pr.goal,
          f"proj:{pr.codename}", "project")
        q(f"Which division runs project {pr.codename}?", pr.division,
          f"proj:{pr.codename}", "project")

    return g


def answer_present(answer: str, body: str) -> bool:
    """Is the answer recoverable from this document?

    Prose capitalises sentence openings and renders amounts with thousands
    separators, so a verbatim comparison would reject answers that are plainly
    there. Compare on a normalised form instead.
    """
    answer = answer.lower()
    low = body.lower()
    if answer in low:
        return True
    needle = answer.replace("eur ", "").replace(".", "").replace(",", "")
    return needle in low.replace(".", "").replace(",", "")


def validate(documents: list[tuple[str, str, str]], gold: list[dict]) -> list[str]:
    """Check the corpus can actually support its own questions.

    A golden set is only evidence if every answer is present in the document
    it points at, and no question has two different correct answers. Both are
    cheap to check and expensive to discover later in a results table.
    """
    problems: list[str] = []
    bodies = {key: body for key, _, body in documents}

    if len(bodies) != len(documents):
        problems.append("duplicate document keys")

    # Every answer must be recoverable from the document it cites.
    for item in gold:
        body = bodies.get(item["source_key"])
        if body is None:
            problems.append(f"question cites a missing document: {item['source_key']}")
            continue
        if not answer_present(item["answer"], body):
            problems.append(f"answer not present in source: {item['question'][:70]}")

    # A question with two different answers cannot be scored.
    seen: dict[str, str] = {}
    for item in gold:
        q, a = item["question"], item["answer"]
        if q in seen and seen[q] != a:
            problems.append(f"ambiguous question with conflicting answers: {q[:70]}")
        seen[q] = a

    return problems


def write_corpus(out: Path, documents: list[tuple[str, str, str]],
                 gold: list[dict]) -> tuple[int, int, float]:
    """Write documents, manifest and golden set. Returns (docs, questions, MB).

    Rewriting into an existing directory is safe and produces byte-identical
    output, which is what makes the corpus reproducible rather than merely
    repeatable.
    """
    out.mkdir(parents=True, exist_ok=True)
    r = random.Random(20260728)  # noqa: S311 - fixture data, not crypto
    manifest = out / "_manifest.jsonl"
    key_to_path: dict[str, str] = {}
    taken: set[str] = set()
    total_bytes = 0

    with manifest.open("w", encoding="utf-8") as mf:
        for key, hint, body in documents:
            name = _filename(r, key)
            shard = opaque_name(key)[:2]
            (out / shard).mkdir(exist_ok=True)
            rel = f"{shard}/{name}"
            # Disambiguate against names claimed in THIS run only. Testing the
            # filesystem instead would rename every document on a rebuild,
            # because the previous run's files are all still sitting there.
            if rel in taken:
                rel = f"{shard}/{opaque_name(key, 'alt')}.md"
            taken.add(rel)
            path = out / rel
            path.write_text(body, encoding="utf-8")
            key_to_path[key] = rel
            total_bytes += len(body.encode("utf-8"))
            mf.write(json.dumps({"path": rel, "key": key, "describes": hint}) + "\n")

    with (out / "_goldset.jsonl").open("w", encoding="utf-8") as gf:
        kept = 0
        for item in gold:
            path = key_to_path.get(item["source_key"])
            if not path:
                continue
            item["source_path"] = path
            gf.write(json.dumps(item) + "\n")
            kept += 1

    return len(documents), kept, total_bytes / 1024 / 1024


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/ostraveen")
    ap.add_argument("--scale", type=int, default=4,
                    help="multiplier on episodic volume; org structure is fixed")
    ap.add_argument("--limit", type=int, default=0, help="stop after N documents")
    args = ap.parse_args()

    documents, gold = collect(args.scale)
    if args.limit:
        documents = documents[: args.limit]

    problems = validate(documents, gold)
    if problems:
        print(f"validation found {len(problems)} problems:")
        for p in problems[:15]:
            print(f"  - {p}")
        if len(problems) > 15:
            print(f"  ... and {len(problems) - 15} more")
        if not args.limit:
            raise SystemExit("refusing to write a corpus that fails its own checks")

    n_docs, n_q, mb = write_corpus(Path(args.out), documents, gold)
    print(f"documents : {n_docs:,}")
    print(f"questions : {n_q:,}")
    print(f"size      : {mb:.1f} MB")
    print(f"output    : {Path(args.out).resolve()}")


if __name__ == "__main__":
    main()
