# The Ostraveen corpus

A closed-world synthetic corpus built to measure retrieval rather than recall.

## Why it exists

Public benchmark corpora share a problem: the model has already read them.
The corpus this repository started with made that concrete. One topic held
Project Gutenberg texts (the Declaration of Independence, the Bill of Rights,
Kennedy's inaugural address) which any current language model can recite
without retrieving anything. Another held machine-generated arithmetic filler,
extremely repetitive and low in distinct information.

With that kind of data, a high score is ambiguous. The system may have
retrieved the right passage, or the model may simply have known the answer.
There is no way to tell the two apart from the results table.

Ostraveen removes the ambiguity. It is an invented Dutch company that does not
exist anywhere on the open web: coined name, coined people, coined systems,
arbitrary numbers. No model has seen any of it. A correct answer to an
Ostraveen question is therefore evidence that retrieval worked, and nothing
else can explain it.

## What is in it

Ostraveen Halbrecht B.V., trading as Ostraveen, builds sensor networks and
predictive maintenance software for port, lock and bridge infrastructure. The
world contains four divisions, 22 teams, 24 named internal systems, 15
numbered policies, and a scaling population of customers, incidents,
architecture decisions and projects.

Twenty document types are generated from these objects: team charters, weekly
minutes, retrospectives, onboarding guides, system overviews, runbooks,
release notes, postmortems, account files, quarterly reviews, escalations,
policies, decision records, project briefs, all-hands notes, audit findings,
vendor assessments, capacity notes, budget memos, interview debriefs and
newsletters.

## Design choices that make it a hard test

**Opaque filenames.** Documents are written into two-character shard
directories under names like `8a/cd02afb7c94c.md`, with a minority given
deliberately messy human names. Nothing in the path indicates what a document
contains, so a retriever cannot match on the filename instead of the content.

**Dense distractors.** Documents of the same type are structurally alike.
Thousands of postmortems share a heading structure and vocabulary, and differ
only in the facts. Lexical overlap alone will not find the right one, which is
what separates a retrieval test from a keyword test.

**Multi-hop questions.** Some answers require two steps, for example finding
which team owns a system and then who leads that team. The two facts live in
different documents.

**Facts that cannot be guessed.** Response times, budgets, device counts and
room numbers are arbitrary. There is no prior a model can fall back on.

## The golden set

`_goldset.jsonl` is generated from the same world objects that produced the
documents, so every answer is ground truth by construction rather than a
judgement made afterwards. Each entry carries the question, the answer, the
document that supports it, a question kind and a hop count.

The build refuses to write a corpus that fails its own checks. Before any file
is written it verifies that every answer is actually recoverable from the
document it cites, and that no question has two conflicting answers. On the
first run those checks caught 201 real defects.

## Building it

```
python -m synthcorp.build --out data/ostraveen --scale 200
```

`--scale` multiplies episodic volume (incidents, customers, decisions) while
the organisational structure stays fixed, so questions about the org remain
stable across sizes. Series belonging to one long-lived entity, such as a
team's weekly minutes, are capped at a believable span: growth comes from more
entities rather than from a team holding fifty years of meetings.

The build is deterministic and idempotent. Rebuilding into an existing
directory produces byte-identical output.

## Measuring with it

```
python scripts/ingest_ostraveen.py --dir data/ostraveen
python scripts/eval_ostraveen.py --corpus data/ostraveen --n 300 --out eval/results/ostraveen.json
```

Two numbers are reported, because they answer different questions:

- **document recall** did the retriever surface the document holding the fact?
- **answer coverage** did the returned text actually contain the answer?

Answer coverage is the stricter measure. A retriever can rank the right
document first and still return a snippet that omits the sentence carrying the
fact, in which case a model reading those snippets cannot answer. Reporting
only document recall hides that failure mode.

Both are reported with a bootstrap confidence interval, and results are broken
down by question kind so a weakness in one category is visible rather than
averaged away.

## Reproducibility

The world is derived from a single seed. `synthcorp/tests/test_world.py` pins
known values from the generated world, which guards something the obvious
determinism test cannot: reordering two random draws shifts the entire world,
and two builds in the same process shift together. The pinned values catch it.
