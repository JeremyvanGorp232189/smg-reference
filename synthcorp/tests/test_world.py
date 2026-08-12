"""Tests for the synthetic corpus generator.

The corpus is only usable as evidence if it is reproducible and if its golden
set is internally consistent. Both properties are easy to break by accident
and cheap to assert, so they are asserted here rather than discovered later in
a results table.
"""

import json

from synthcorp.build import answer_present, collect, validate, write_corpus
from synthcorp.world import build_world, opaque_name


def test_world_is_deterministic():
    a, b = build_world(scale=2), build_world(scale=2)
    assert [p.name for p in a.people] == [p.name for p in b.people]
    assert [t.lead.name for t in a.teams] == [t.lead.name for t in b.teams]
    assert [i.iid for i in a.incidents] == [i.iid for i in b.incidents]


def test_world_matches_pinned_values():
    """Guards the order of random draws, which the two-builds comparison above
    cannot: reordering two draws shifts the whole world, and both builds shift
    together. These values are pinned against the corpus that was generated
    and ingested, so a change here means the published corpus is stale.
    """
    w = build_world(scale=200)
    tidewright = w.team("Tidewright")
    assert tidewright.lead.name == "Wouter Brummelkamp"
    assert tidewright.room == "Utrecht room B1.27"
    assert tidewright.ritual == "Blackwater review"


def test_entity_names_are_unique():
    """A duplicate name makes every question about that name ambiguous."""
    w = build_world(scale=8)
    for label, names in [
        ("teams", [t.name for t in w.teams]),
        ("systems", [s.name for s in w.systems]),
        ("customers", [c.name for c in w.customers]),
        ("policies", [p.code for p in w.policies]),
        ("incidents", [i.iid for i in w.incidents]),
        ("projects", [p.codename for p in w.projects]),
    ]:
        assert len(names) == len(set(names)), f"duplicate {label}"


def test_golden_answers_are_present_in_their_sources():
    documents, gold = collect(scale=2)
    assert validate(documents, gold) == []


def test_golden_set_covers_multiple_question_kinds():
    _, gold = collect(scale=2)
    kinds = {g["kind"] for g in gold}
    assert {"org", "system", "policy", "incident", "multihop"} <= kinds
    assert any(g["hops"] == 2 for g in gold), "no multi-hop questions generated"


def test_filenames_leak_no_entity_names():
    """Opaque paths are the point: a retriever must not be able to match on
    the filename instead of the content."""
    documents, _ = collect(scale=1)
    w = build_world(scale=1)
    secrets = {t.name.lower() for t in w.teams} | {s.name.lower() for s in w.systems}
    for key, _, _ in documents:
        stem = opaque_name(key).lower()
        assert not any(s in stem for s in secrets)


def test_rebuild_is_idempotent(tmp_path):
    """Writing twice into the same directory must not rename anything.

    An earlier version disambiguated filenames by testing the filesystem, so a
    rebuild found every path already occupied and gave all documents their
    fallback name. The manifest and the golden set then disagreed with the
    files actually on disk.
    """
    documents, gold = collect(scale=1)
    first = write_corpus(tmp_path, documents, gold)
    manifest_a = (tmp_path / "_manifest.jsonl").read_text(encoding="utf-8")
    gold_a = (tmp_path / "_goldset.jsonl").read_text(encoding="utf-8")

    second = write_corpus(tmp_path, documents, gold)
    assert first == second
    assert (tmp_path / "_manifest.jsonl").read_text(encoding="utf-8") == manifest_a
    assert (tmp_path / "_goldset.jsonl").read_text(encoding="utf-8") == gold_a


def test_corpus_is_identical_across_processes(tmp_path):
    """Determinism has to hold across a restart, not just within one run.

    Python randomises str.__hash__ per process, so a builtin hash() anywhere in
    the generator produces a different corpus on every invocation while every
    same-process check still passes. Only a subprocess comparison catches it.
    """
    import subprocess
    import sys

    def build(out):
        subprocess.run(  # noqa: S603 - fixed argv, sys.executable is not user input
            [sys.executable, "-m", "synthcorp.build", "--out", str(out), "--scale", "1"],
            capture_output=True, check=True,
        )

    def snapshot(root):
        return {
            str(f.relative_to(root)): f.read_bytes()
            for f in sorted(root.rglob("*")) if f.is_file()
        }

    first, second = tmp_path / "a", tmp_path / "b"
    build(first)
    build(second)
    assert snapshot(first) == snapshot(second)


def test_manifest_is_well_formed_and_complete(tmp_path):
    documents, gold = collect(scale=1)
    n_docs, _, _ = write_corpus(tmp_path, documents, gold)
    lines = (tmp_path / "_manifest.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == n_docs
    for line in lines:
        entry = json.loads(line)
        assert (tmp_path / entry["path"]).is_file()


def test_golden_questions_point_at_files_that_exist(tmp_path):
    documents, gold = collect(scale=1)
    write_corpus(tmp_path, documents, gold)
    items = [
        json.loads(line)
        for line in (tmp_path / "_goldset.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert items
    for item in items:
        body = (tmp_path / item["source_path"]).read_text(encoding="utf-8")
        assert answer_present(item["answer"], body)


def test_documents_are_substantial():
    documents, _ = collect(scale=1)
    assert len(documents) > 1000
    assert all(len(body) > 200 for _, _, body in documents)
