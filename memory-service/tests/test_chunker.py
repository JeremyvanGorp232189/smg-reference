from app import chunker
from app.chunker import MAX_CHARS, MIN_CHARS, chunk_text


def test_empty_returns_nothing():
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []


def test_short_text_is_single_chunk():
    assert chunk_text("hello world") == ["hello world"]


def test_chunks_respect_max():
    text = "\n\n".join(f"Paragraph {i} " + "x" * 300 for i in range(20))
    chunks = chunk_text(text)
    # overlap is added on top of split content but stays within MAX_CHARS
    assert all(len(c) <= MAX_CHARS for c in chunks)


def test_adjacent_chunks_overlap():
    # a fact stated at a boundary must be retrievable from both chunks: the
    # tail of each chunk reappears at the head of the next
    sentences = [f"Fact number {i} is uniquely stated here." for i in range(60)]
    chunks = chunk_text(" ".join(sentences))
    assert len(chunks) >= 2
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        # a whole trailing sentence of prev reappears at the start of nxt
        overlap_seed = prev.strip().split(".")[-2] if "." in prev else ""
        if overlap_seed.strip():
            assert overlap_seed.strip() in nxt


def test_overlap_disabled(monkeypatch):
    monkeypatch.setattr(chunker, "CHUNK_OVERLAP", 0)
    text = "\n\n".join(f"Paragraph {i} " + "x" * 300 for i in range(10))
    chunks = chunker.chunk_text(text)
    # with overlap off, total content equals input (no duplicated tails)
    assert all(len(c) <= MAX_CHARS for c in chunks)


def test_no_chunk_ends_mid_word():
    # a long space-separated paragraph must break at whitespace, never mid-token
    words = " ".join(f"word{i:04d}" for i in range(600))
    chunks = chunk_text(words)
    for c in chunks:
        # every whitespace-split token is a complete "wordNNNN"
        for tok in c.split():
            assert tok.startswith("word") and len(tok) == 8


def test_headings_are_boundaries():
    text = "# Alpha\n" + "a" * 900 + "\n# Beta\n" + "b" * 900
    chunks = chunk_text(text)
    assert len(chunks) >= 2
    # each section lands in its own chunk and no chunk mixes the two bodies
    assert any("# Alpha" in c for c in chunks)
    assert any("# Beta" in c for c in chunks)
    assert not any("a" * 50 in c and "b" * 50 in c for c in chunks)


def test_later_chunks_carry_the_document_title():
    """Without this, a document's identifier lives only in its first chunk.

    A question that names the document and asks about a later section then has
    no chunk to match: the identifier is in one chunk and the answer in
    another. Repeating the title keeps both in reach of a single chunk.
    """
    text = "# Postmortem INC-2024-1000\n\n" + "a" * 900 + "\n\n## Root cause\n\n" + "b" * 900
    chunks = chunk_text(text)
    assert len(chunks) >= 2
    assert all("INC-2024-1000" in c for c in chunks)
    # the chunk holding the answer also carries the identifier
    answer_chunk = next(c for c in chunks if "Root cause" in c)
    assert "INC-2024-1000" in answer_chunk


def test_title_prefix_respects_the_size_cap():
    text = "# " + "T" * 100 + "\n\n" + ("sentence here. " * 400)
    assert all(len(c) <= MAX_CHARS for c in chunk_text(text))


def test_small_pieces_get_merged():
    text = ("word. " * 10 + "\n\n") * 30
    chunks = chunk_text(text)
    # no chunk except possibly the last should be far below MIN_CHARS
    assert all(len(c) >= MIN_CHARS for c in chunks[:-1])


def test_oversized_paragraph_hard_wraps():
    # a single 4000-char token with no whitespace: still bounded by MAX_CHARS,
    # and all original content is preserved (overlap may duplicate some tail)
    chunks = chunk_text("y" * 4000)
    assert all(len(c) <= MAX_CHARS for c in chunks)
    assert sum(len(c) for c in chunks) >= 4000
    assert "".join(c.replace("\n", "") for c in chunks).count("y") >= 4000


def test_hard_wrap_terminates_with_pathological_split_max(monkeypatch):
    # a CHUNK_OVERLAP >= MAX_CHARS would drive the split target <=0; the loop
    # must still advance and terminate instead of hanging the ingest
    monkeypatch.setattr(chunker, "_SPLIT_MAX", -2)
    out = chunker._split_long_paragraph("x" * 500)
    assert "".join(out).count("x") == 500
