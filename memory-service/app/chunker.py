"""Header-aware chunker: markdown headings are hard boundaries, paragraphs are
soft boundaries, target 200-1500 characters per chunk, with a small
sentence-aware overlap so a fact that straddles a chunk boundary stays
retrievable from both sides (without overlap, boundary content is severed and
its embedding diluted - a real cause of misses on long documents)."""

import os
import re

# Bump whenever a change here would produce different chunks for the same
# input. The ingest folds this into its content hash, so a re-ingest re-chunks
# instead of trusting vectors that were built by an older splitter.
CHUNKER_VERSION = 2

MIN_CHARS = 200
MAX_CHARS = 1500
# characters of trailing context carried into the next chunk; snapped to a
# sentence boundary so the overlap is clean text, not a mid-sentence fragment
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", "150"))
# content is split to leave room for the overlap prefix, so the final chunk
# (overlap + content) still respects MAX_CHARS and stays within the embedding
# model's token budget. Floored at MIN_CHARS so a pathological CHUNK_OVERLAP
# (>= MAX_CHARS) can never drive the split target to <=0, which would stall the
# long-paragraph splitter in a non-progressing loop.
_SPLIT_MAX = max(MIN_CHARS, MAX_CHARS - CHUNK_OVERLAP - 2) if CHUNK_OVERLAP > 0 else MAX_CHARS

_HEADING = re.compile(r"^#{1,6}\s", re.MULTILINE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_TITLE_LINE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)
# a title longer than this is prose, not an identifier, and is not worth
# spending part of every chunk's budget on
MAX_CONTEXT_CHARS = 120


def _document_context(text: str) -> str:
    """The document's own title line, to be carried into its later chunks.

    Splitting on headings means the title - and with it the document's
    identifier - stays in the first chunk only. A question that names the
    document and asks about something in a later section then matches nothing:
    the identifier is in one chunk, the answer in another, and no single chunk
    holds both. Repeating the title in each chunk closes that gap for the
    lexical and vector lanes alike.
    """
    match = _TITLE_LINE.search(text)
    if not match:
        return ""
    title = match.group(1).strip()
    return title if len(title) <= MAX_CONTEXT_CHARS else ""


def chunk_text(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= MAX_CHARS:
        return [text]

    # split on headings first, then paragraphs
    sections: list[str] = []
    last = 0
    for match in _HEADING.finditer(text):
        if match.start() > last:
            sections.append(text[last : match.start()])
        last = match.start()
    sections.append(text[last:])

    # reserve room up front for the title prefix, so a chunk still fits the
    # cap once the context is prepended
    context = _document_context(text)
    budget = max(MIN_CHARS, _SPLIT_MAX - len(context) - 2) if context else _SPLIT_MAX

    chunks: list[str] = []
    for section in sections:
        # overlap is added within a section only: headings are hard semantic
        # boundaries, so a chunk under one heading must not carry text from a
        # different heading's section
        pieces = [p for p in _split_section(section.strip(), budget) if p]
        chunks.extend(_add_overlap(pieces))

    # merge undersized trailing pieces forward
    merged: list[str] = []
    for chunk in chunks:
        if merged and len(merged[-1]) < MIN_CHARS and len(merged[-1]) + len(chunk) <= budget:
            merged[-1] = f"{merged[-1]}\n\n{chunk}"
        else:
            merged.append(chunk)

    if not context:
        return merged
    return [chunk if context in chunk else f"{context}\n\n{chunk}" for chunk in merged]


def _overlap_tail(text: str) -> str:
    """The last whole sentence(s) of a chunk, up to CHUNK_OVERLAP chars, used as
    the leading context of the next chunk. Snapping to a sentence start keeps
    the overlap readable instead of beginning mid-word."""
    if CHUNK_OVERLAP <= 0 or len(text) <= CHUNK_OVERLAP:
        return text if CHUNK_OVERLAP > 0 else ""
    tail = text[-CHUNK_OVERLAP:]
    # start the overlap on a sentence boundary if there is one in range, else
    # on a word boundary, so it never begins mid-token
    match = _SENTENCE_END.search(tail)
    if match:
        tail = tail[match.end() :]
    else:
        space = tail.find(" ")
        if space != -1:
            tail = tail[space + 1 :]
    return tail.strip()


def _add_overlap(chunks: list[str]) -> list[str]:
    if CHUNK_OVERLAP <= 0 or len(chunks) < 2:
        return chunks
    out = [chunks[0]]
    for prev, chunk in zip(chunks, chunks[1:], strict=False):
        tail = _overlap_tail(prev)
        out.append(f"{tail}\n\n{chunk}" if tail else chunk)
    return out


def _split_section(section: str, budget: int = _SPLIT_MAX) -> list[str]:
    if len(section) <= budget:
        return [section]
    out: list[str] = []
    current = ""
    for para in section.split("\n\n"):
        if len(current) + len(para) + 2 <= budget:
            current = f"{current}\n\n{para}".strip()
        else:
            if current:
                out.append(current)
            # a paragraph that alone exceeds the cap is split at sentence
            # boundaries (not mid-word) so no chunk begins or ends on a
            # severed token
            if len(para) > budget:
                out.extend(_split_long_paragraph(para, budget))
                current = out.pop() if out else ""
            else:
                current = para
    if current:
        out.append(current)
    return out


def _split_long_paragraph(para: str, budget: int = _SPLIT_MAX) -> list[str]:
    """Split an over-long paragraph on sentence boundaries, packing sentences up
    to MAX_CHARS. A single sentence longer than the cap is hard-wrapped at the
    last whitespace before the limit rather than mid-word."""
    # a strictly positive wrap width, so both the loop guard and the cut always
    # make progress even if _SPLIT_MAX were mis-tuned to <=0 (a CHUNK_OVERLAP
    # >= MAX_CHARS); otherwise len(sentence) > _SPLIT_MAX would stay true down to
    # the empty string and hang the ingest
    limit = max(1, budget)
    out: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(para):
        if len(current) + len(sentence) + 1 <= limit:
            current = f"{current} {sentence}".strip()
            continue
        if current:
            out.append(current)
            current = ""
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        current = sentence
    if current:
        out.append(current)
    return out
