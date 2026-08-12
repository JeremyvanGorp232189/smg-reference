# Getting the Ostraveen corpus

The corpus is 135,388 markdown files, about 126 MB on disk. There are two ways
to obtain it, and they produce the same bytes.

## Option 1: generate it

```
python -m synthcorp.build --out data/ostraveen --scale 200
```

Takes roughly twelve minutes and needs no network access, no API key and no
download. This is the recommended route.

The generator is deterministic: the same command produces a byte-identical
corpus on any machine, and rebuilding into an existing directory overwrites it
with the same content rather than duplicating it. That property is enforced by
a test which builds twice in separate subprocesses and compares every file,
because the obvious same-process check cannot see the failure mode that
actually occurred here. An identifier was once derived from Python's builtin
`hash()`, which is randomised per process, so every regeneration silently
produced a different corpus while every in-process check still passed.

## Option 2: download the archive

A compressed archive is published as a release asset. Unpack it into `data/`:

```
tar xzf ostraveen-corpus.tar.gz -C data/
```

The archive exists for convenience only. It is **not** committed to the
repository: 135,388 files would make every clone slow and bloat the git index
permanently, for data that one command regenerates exactly.

## What is in it

An invented Dutch company, Ostraveen, building sensor networks for port and
waterway infrastructure. Four divisions, 22 teams, 24 named internal systems,
15 numbered policies, and a scaling population of customers, incidents,
architecture decisions and projects. Twenty document types are rendered from
those objects: charters, weekly minutes, retrospectives, runbooks, postmortems,
account files, quarterly reviews, escalations, policies, decision records,
project briefs, audit findings, vendor assessments, budget memos and more.

Nothing in it exists on the open web. That is the point: a language model
cannot answer a question about Ostraveen from memory, so a correct answer is
attributable to retrieval and nothing else.

## The question set

`data/ostraveen/_goldset.jsonl` holds 1,745 questions. Each entry carries the
question, the answer, the document that supports it, a question type and a hop
count. The set is derived from the same objects that produced the documents, so
each answer is ground truth by construction rather than by later judgement.

The build refuses to write a corpus that fails its own checks: before any file
is written it verifies that every answer is actually recoverable from the
document it cites, and that no question has two conflicting answers. On the
first run those checks caught 201 real defects.

`data/ostraveen/_manifest.jsonl` maps each opaque filename back to what the
document is, for provenance. Filenames themselves are deliberately meaningless
(`3f/3ff4ed894699.md`) so that a retriever cannot match on the path instead of
the content.

## Loading and evaluating

```
python scripts/ingest_ostraveen.py --dir data/ostraveen
python scripts/eval_ostraveen.py --n 300 --out eval/results/ostraveen.json
python eval/make_portfolio_figures.py
```

Ingest needs a `VOYAGE_API_KEY` for embeddings. Without one the service stores
null vectors and the four non-vector lanes still work, so the pipeline can be
exercised end to end without a key.
