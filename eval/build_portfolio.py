"""Rebuild the placement portfolio addressing the assessor's feedback.

The first submission scored 5.275. The feedback named specific, fixable
problems, and this script produces a document that answers each one:

  C7  no title page, abstract or table of contents, references mid-document,
      results as prose            -> front matter, styled headings, a TOC field,
                                     figures, references moved to the end
  B5  implementation claims with no evidence
  B6  headline accuracy figure resting on a self-test, no working code shared
                                  -> a labelled benchmark, per-lane ablation,
                                     confidence intervals, and a reproduction
                                     chapter pointing at runnable code
  C9  engaged only with the favourable half of the company review
                                  -> the lower final review addressed directly

The portfolio has a 7,000-word ceiling. The original body text ran past
12,000, so every chapter here is written condensed rather than carried over
verbatim; the facts and the honesty framing are preserved, the padding is not.
The script counts its own words and refuses to save over the limit, so the
constraint is enforced rather than remembered.

Usage: python eval/build_portfolio.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

SRC = Path("tmp/portfolio_paras.json")
FIGURES = Path("docs/report/figures")
OUT = Path("C:/Users/jerem/Desktop/Placement Portfolio Assignment v2.docx")

INK = RGBColor(0x0B, 0x0B, 0x0B)
SECONDARY = RGBColor(0x52, 0x51, 0x4E)

WORD_LIMIT = 7000

# Every piece of text that lands in the document is also collected here, so the
# word count is computed from what was actually written, not estimated.
_WORDS: list[str] = []


def _count(text: str) -> None:
    _WORDS.append(text)


def word_total() -> int:
    return sum(len(t.split()) for t in _WORDS)



# Per question: (with-tool screenshots, without-tool screenshots, measured
# with-tool result, measured without-tool result). Counts and outcomes
# transcribed from the annotated portfolio run; images extracted in the same
# order by eval/extract_run_shots.py.
RUNS: list[tuple[int, int, str, str]] = [
    (3, 5, "10 s, correct", "7 min 24 s, correct"),
    (2, 1, "7 s, correct", "over 10 min, cut off, no answer"),
    (1, 1, "3 s, correct", "30 s, correct"),
    (1, 1, "13 s, correct", "2 s, correct"),
    (1, 2, "7 s, correct", "30 s, correct"),
    (1, 2, "7 s, correct", "30 s, correct"),
    (1, 1, "6 s, correct", "7 s, correct"),
    (1, 1, "9 s, correct", "over 10 min, still running, no answer"),
    (1, 1, "9 s, correct", "4 s, correct"),
    (2, 2, "8 s, correct", "over 10 min, cut off, no answer"),
]



def banner(doc: docx.document.Document, text: str, fill: str,
           ink: str = "FFFFFF", size: int = 11) -> None:
    """A shaded label bar, so run evidence stays scannable between screenshots."""
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(10)
    para.paragraph_format.space_after = Pt(4)
    run = para.add_run(text)
    run.bold = True
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(ink)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    para.paragraph_format.element.get_or_add_pPr().append(shd)
    _count(text)


def figure_plain(doc: docx.document.Document, name: str, width: float = 5.9) -> None:
    """An evidence image without its own numbered caption."""
    path = FIGURES / name
    if not path.exists():
        doc.add_paragraph(f"[missing figure: {name}]")
        return
    doc.add_picture(str(path), width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER


def placeholder(doc: docx.document.Document, label: str, hint: str,
                lines: int = 12) -> None:
    """Reserved space for a screenshot the author still has to take."""
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = para.add_run(f"[ {label} ]")
    run.bold = True
    run.font.size = Pt(10)
    run.font.color.rgb = SECONDARY
    _count(label)

    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = para.add_run(hint)
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = SECONDARY
    _count(hint)

    for _ in range(lines):
        doc.add_paragraph()


def add_page_numbers(doc: docx.document.Document) -> None:
    """Page N of M in the footer, so the TOC and citations can be followed."""
    footer = doc.sections[0].footer
    para = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def field(instruction: str) -> None:
        run = para.add_run()
        begin = OxmlElement("w:fldChar")
        begin.set(qn("w:fldCharType"), "begin")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = instruction
        end = OxmlElement("w:fldChar")
        end.set(qn("w:fldCharType"), "end")
        for node in (begin, instr, end):
            run._r.append(node)

    para.add_run("Page ")
    field("PAGE")
    para.add_run(" of ")
    field("NUMPAGES")
    for run in para.runs:
        run.font.size = Pt(9)
        run.font.color.rgb = SECONDARY


def table(doc: docx.document.Document, headers: list[str], rows: list[list[str]],
          cap: str | None = None) -> None:
    """A results table. Numbers belong here rather than in running prose."""
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    for cell, text in zip(t.rows[0].cells, headers, strict=True):
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True
        run.font.size = Pt(9)
        _count(text)
    for row in rows:
        cells = t.add_row().cells
        for cell, text in zip(cells, row, strict=True):
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(text))
            run.font.size = Pt(9)
            _count(str(text))
    if cap:
        caption(doc, cap)
    doc.add_paragraph()


def add_toc_field(doc: docx.document.Document) -> None:
    """A real Word TOC field, populated when the reader opens the file."""
    para = doc.add_paragraph()
    run = para.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = r'TOC \o "1-2" \h \z \u'
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    marker = OxmlElement("w:t")
    marker.text = "Right-click and choose Update Field to build the table of contents."
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instr, separate, marker, end):
        run._r.append(node)


def caption(doc: docx.document.Document, text: str) -> None:
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.font.size = Pt(9)
    run.font.color.rgb = SECONDARY
    run.italic = True
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _count(text)


def figure(doc: docx.document.Document, name: str, cap: str, width: float = 6.1) -> None:
    path = FIGURES / name
    if not path.exists():
        doc.add_paragraph(f"[missing figure: {name}]")
        return
    doc.add_picture(str(path), width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption(doc, cap)


def heading(doc: docx.document.Document, text: str, level: int) -> None:
    doc.add_heading(text, level=level)
    _count(text)


def body(doc: docx.document.Document, text: str) -> None:
    para = doc.add_paragraph(text)
    para.paragraph_format.space_after = Pt(6)
    _count(text)


def bullets(doc: docx.document.Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")
        _count(item)


def title_page(doc: docx.document.Document) -> None:
    for _ in range(5):
        doc.add_paragraph()
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = t.add_run("Stage Memory Graph")
    run.bold = True
    run.font.size = Pt(28)
    run.font.color.rgb = INK

    s = doc.add_paragraph()
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = s.add_run("A verifiable retrieval service for internal engineering knowledge")
    run.font.size = Pt(14)
    run.font.color.rgb = SECONDARY

    doc.add_paragraph()
    for line in [
        "Work Placement Portfolio, Data Science and Artificial Intelligence",
        "Breda University of Applied Sciences",
        "",
        "Jeremy van Gorp, student number 232189",
        "Placement company: Basic-Fit Tech",
        "Academic mentor: Mohsen Davarynejad",
        "Company supervisor: Remco Dekkers",
        "Academic year 2025-2026",
        "Second submission",
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(line)
        run.font.size = Pt(11)
    doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)


def abstract(doc: docx.document.Document, before: dict, after: dict,
             lanes: dict) -> None:
    heading(doc, "Abstract", 1)
    body(doc,
         "Engineers at Basic-Fit Tech answered questions about internal systems by "
         "pasting documents into an AI assistant: slow, leaky and inconsistent. This "
         "placement produced Stage Memory Graph, a retrieval service that keeps the "
         "corpus in one Postgres instance and returns the smallest relevant slice to "
         "an assistant over the Model Context Protocol, local-first by default so no "
         "third party sees company data. Five retrieval strategies run in parallel "
         "and are merged: dense vectors, full-text search, trigram fuzzy matching, "
         "literal identifier matching and a knowledge graph over extracted entities.")
    body(doc,
         "Every claim in this report is measured rather than asserted, on two "
         "benchmarks. The first is a public dataset with human relevance "
         "judgements, which makes the results comparable to published work. The "
         "second is a generated closed-world corpus of 135,388 documents about an "
         "invented company, built because public datasets have been read by the "
         "models being tested; there, a correct answer can only be explained by "
         "retrieval. An earlier accuracy claim that rested on a self-test is "
         "withdrawn and replaced by these measurements.")

    table(doc,
          ["Measure", "Result", "Comparison"],
          [
              ["Recall@10, merged lanes",
               f"{lanes['fused']['recall@10']:.3f}",
               f"best single lane {lanes['vector_only']['recall@10']:.3f}"],
              ["nDCG@10, merged lanes",
               f"{lanes['fused']['ndcg@10']:.3f}",
               f"best single lane {lanes['vector_only']['ndcg@10']:.3f}"],
              ["Answer coverage, invented corpus",
               f"{after['answer_coverage']:.3f}",
               f"95% CI [{after['answer_coverage_ci95'][0]:.3f}, "
               f"{after['answer_coverage_ci95'][1]:.3f}]"],
              ["Recall@1 before the defect was fixed", f"{before['recall@1']:.3f}", ""],
              ["Recall@1 after the defect was fixed", f"{after['recall@1']:.3f}",
               f"+{after['recall@1'] - before['recall@1']:.3f}"],
          ],
          "Table 1. Headline results. The first two rows use 200 queries with published "
          "relevance judgements; the rest use 300 questions about the invented company.")

    body(doc,
         "The case made on placement had three parts: cheaper, faster and more "
         "accurate than pasting documents. This report proves two of the three. The "
         "cost saving was real but its billing dashboard is company-internal and "
         "reproducing the load would mean a commercial API at production volume, so "
         "cost is recorded as an observation. Speed and accuracy are measured on a "
         "server rented at my own expense, against a dataset I built, with code any "
         "reader can run. The speed gap is not subtle. With the tool, an agent "
         "answered all ten test questions correctly in 3 to 13 seconds. Searching "
         "the same 135,388 documents with plain file tools, it answered seven, and "
         "three questions ran past a ten-minute limit and never finished. Chapter "
         "9 gives the commands to reproduce every number in this report.")
    doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)


def contents(doc: docx.document.Document) -> None:
    heading(doc, "Table of Contents", 1)
    add_toc_field(doc)
    doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)


def company_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Company And Project Context", 1)

    heading(doc, "1.1 The company", 2)
    body(doc,
         "Basic-Fit is Europe's largest fitness chain, grown to more than 1,400 clubs "
         "in seven countries and past five million members by 2026. Its mission is "
         "making fitness accessible to everyone; the market position is mass-market "
         "budget fitness, from 19.99 euro per four weeks, with a 2026 strategy that "
         "shifts from transactions to community, AI-personalised member journeys and "
         "a franchise model. Members interact through three membership tiers, the "
         "Basic-Fit App, group classes, kiosks and the MyBasic-Fit portal. "
         "Engineering is split between Tilburg, where I sat, and the Hoofddorp hub "
         "my project served.")

    heading(doc, "1.2 Where the project fits", 2)
    body(doc,
         "Stage Memory Graph is a self-hosted, local-first memory layer that lets "
         "Claude and any assistant speaking the Model Context Protocol (Anthropic, "
         "2024) search Basic-Fit's internal "
         "documentation without sending data to a third party: Postgres 16 with "
         "pgvector and Apache AGE holding vectors, full-text search and a property "
         "graph in one query plan, with a local Ollama embedder and in-process GLiNER "
         "entity extraction. It supports the Member Team's OKR of applying AI where "
         "it delivers measurable improvement, with before-and-after comparison as "
         "the stated success test.")

    heading(doc, "1.3 Organisation and my position", 2)
    body(doc,
         "Figure 1 places my role in the organisation; departments without bearing "
         "on the project are grouped, as the assignment permits. I report to Remco "
         "Dekkers, Manager IT Development, and for most of the placement he was my "
         "only regular contact. Later on I also worked with Murat and, through him, "
         "with several others from Youri van Baast's Member Team, the team the "
         "project serves. The legal and data-protection constraints on the design "
         "came from Ellen Kremers (DPO) and Helene Bolou.")
    figure(doc, "org-chart.png",
           "Figure 1. Organisational chart with my own position marked. Generated by "
           "eval/make_org_chart.py.", width=5.4)
    body(doc,
         "Work runs on hybrid Scrum with quarterly OKRs: two-week sprints, daily "
         "standups, blameless retrospectives, sprint demos to stakeholders, and a "
         "culture where every release needs a rollback strategy and nothing ships "
         "with critical vulnerabilities.")


def provenance_chapter(doc: docx.document.Document) -> None:
    heading(doc, "What Can And Cannot Be Verified", 1)
    body(doc,
         "A report should separate what a reader can verify from what they are "
         "asked to take on trust. This chapter sorts every claim in this report "
         "into one of those two boxes before any of them are made.")

    heading(doc, "2.1 Verifiable now", 2)
    body(doc,
         "Three chapters carry the evidence. Chapter 8 measures retrieval on a "
         "reference implementation rebuilt in my own time and at my own expense, on "
         "a corpus generated from a seed. Chapter 12 lists ten test questions whose "
         "answers exist nowhere outside that corpus, and Chapter 13 shows both "
         "agent runs answering them, screenshot by screenshot, with durations. The "
         "code runs, the corpus regenerates byte for byte, and the question set "
         "ships with it. Chapter 9 gives the commands; a wrong number can be "
         "demonstrated wrong.")

    heading(doc, "2.2 Observed on placement, not reproducible", 2)
    body(doc,
         "Token counts, billing figures, adoption and the hackathon response were "
         "real observations, but they were made on company systems and my access "
         "ended with the placement. Where such a claim appears it is marked as an "
         "observation, not dressed as a measurement. One claim is withdrawn "
         "outright: the accuracy figure in the first version came from a handful "
         "of manual queries and sat three pages from a limitations section "
         "admitting there was no benchmark. What replaces it is layered: "
         "the benchmark numbers of Chapter 8, and the recorded ten-question runs "
         "of Chapter 13, where every answer sits next to the screenshot that "
         "produced it.")
    body(doc,
         "The cost saving stays in this category permanently. Verifying it would take "
         "either the original deployment, which the handover ended, or reproducing "
         "the load on a commercial API at production volume, an expense that would "
         "prove a number rather than an ability. I spent instead on what could be "
         "proven: a rented server running the rebuilt system against a dataset I "
         "generated myself, both in the linked repositories. That covers speed and "
         "accuracy, two of the three claims; the third stays an observation.")

    heading(doc, "2.3 Why the stack in Chapter 8 differs", 2)
    body(doc,
         "The original runs on company infrastructure with company data, neither of "
         "which I could take with me. The corpus here is invented rather than "
         "internal; embeddings come from Voyage rather than local Ollama, because a "
         "hosted embedder made the rebuild affordable on hardware I pay for. The "
         "retrieval architecture, the five lanes, the fusion, the Apache AGE graph "
         "and the evaluation method are the same. Chapters 8 and 13 therefore show "
         "that the architecture works and can be measured, not that the production "
         "deployment scores those numbers on company data.")

    heading(doc, "2.4 What was new to me", 2)
    body(doc,
         "Two things shaped the work. First, building inside rules about sensitive "
         "data: deciding what may leave the network drove more of the architecture "
         "than any performance consideration. Second, building without documentation. "
         "Vectors I knew; Apache AGE I did not, and running a property graph inside "
         "Postgres next to pgvector and full-text search has few worked examples. "
         "Much of the time went to workarounds no guide describes, none of it visible "
         "in the result, and there were points where I did not know whether it would "
         "come together. What settled it is that the rebuild behaves close to the "
         "original: not identical, but near enough to show I learned the "
         "architecture rather than one environment.")


def ethics_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Ethical And Legal Analysis", 1)

    heading(doc, "3.1 Regulatory context", 2)
    body(doc,
         "Basic-Fit operates in seven EU jurisdictions, placing it under the GDPR "
         "(European Parliament & Council, 2016) and the phased EU AI Act (European "
         "Parliament & Council, 2024). The corpus indexes API specifications, "
         "database schemas, plans, postmortems and meeting transcripts naming "
         "employees, so employee PII and trade secrets are both in scope.")

    heading(doc, "3.2 Data governance and GDPR", 2)
    body(doc,
         "The local-first build keeps everything in one Postgres volume: no data "
         "processing agreement needed, no Article 44 transfer obligations, "
         "accountability under Article 5(2) through an audit_log row per call, and "
         "erasure reduced to a single SQL DELETE. The opt-in Voyage variant does "
         "cross the boundary and was made conditional on documented legal review, "
         "following the guidance of Ellen Kremers (DPO) and Helene Bolou. "
         "That split, safe "
         "by default and fast by explicit choice, is the chapter's design in one "
         "sentence.")

    heading(doc, "3.3 Fairness, transparency and remaining gaps", 2)
    body(doc,
         "As a retrieval system the classical generative fairness concerns apply "
         "weakly, but tunable fusion weights could systematically up-rank one team's "
         "documents, which is why every hit returns its source, score and "
         "contributing lane, and provenance is inspectable per chunk. Gaps I would "
         "close next: automatic PII redaction at ingestion, and a central AI Tool "
         "Register recording every tool, its data and its DPA status, for which this "
         "project is a clean reference pattern.")


def research_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Integration Of Research And Theory", 1)

    heading(doc, "4.1 Retrieval foundations", 2)
    body(doc,
         "The system is structurally retrieval-augmented generation, introduced by "
         "Lewis et al. (2020) and surveyed as a maturing field by Gao et al. "
         "(2023), with the parametric model client-side and the memory in Postgres. "
         "The vector lane follows dense passage retrieval (Karpukhin et al., 2020; "
         "Reimers & Gurevych, 2019). The lexical lane runs Postgres full-text "
         "ranking as a native approximation of BM25 (Robertson & Zaragoza, 2009), "
         "kept because sparse methods frequently beat dense ones out of domain "
         "(Thakur et al., 2021). A literal lane covers tokenised identifiers that "
         "neither stems nor embeds well.")

    heading(doc, "4.2 Fusion, graph and extraction", 2)
    body(doc,
         "The five lanes are merged with Reciprocal Rank Fusion at k=60 (Cormack et "
         "al., 2009), chosen because it is rank-only and needs no score calibration "
         "across heterogeneous scorers. The graph lane traverses an Apache AGE "
         "property graph of documents, chunks, topics and entities (Hogan et al., "
         "2021), the same entity-graph-over-corpus idea that GraphRAG later showed "
         "working at scale (Edge et al., 2024), populated here by GLiNER zero-shot "
         "entity extraction at a 50M-parameter footprint (Zaratiana et al., 2023). A cross-encoder reranker (Nogueira & "
         "Cho, 2019) and HyDE query expansion (Gao et al., 2022) are implemented but "
         "off by default: measured latency cost outweighed their gain here.")

    heading(doc, "4.3 Process, architecture and governance", 2)
    body(doc,
         "The lifecycle followed adapted CRISP-DM (Chapman et al., 2000). The single "
         "FastAPI service follows Newman's (2015) caution against premature "
         "decomposition for a one-engineer project. The local-first default is the "
         "engineering translation of the EU AI Act and of Floridi et al. (2018). "
         "The main gap between theory and practice: retrieval papers evaluate on "
         "public benchmarks, while an internal corpus is small, heterogeneous and "
         "confidential, which is exactly the gap the closed-world corpus in Chapter "
         "8 was built to close.")

    heading(doc, "4.4 Existing solutions, compared critically", 2)
    body(doc,
         "Managed vector databases such as Pinecone, Weaviate and Qdrant offer "
         "better approximate-nearest-neighbour engineering than pgvector, but "
         "they are vector-only: the identifier queries that dominate internal "
         "documentation are precisely where dense retrieval is weakest (Thakur "
         "et al., 2021), and the hosted versions require a data processing "
         "agreement before a single document is indexed. Elasticsearch is the "
         "strongest alternative and the honest comparison: its lexical ranking "
         "is more mature than Postgres full-text search, and had ranking quality "
         "been the only criterion it would likely have won. It lost on operating "
         "cost for one engineer, a separate cluster beside the system of record, "
         "and on having no property graph. Enterprise search products such as "
         "Glean are the closest product fit but move the corpus off-premises, "
         "which the data constraint rules out before features are discussed.")
    body(doc,
         "GraphRAG (Edge et al., 2024) validates the entity-graph idea this "
         "design uses, but builds its graph with model calls at indexing time, "
         "so cost scales with corpus size and the graph changes when the model "
         "does; extracting entities with a small local model keeps indexing "
         "deterministic and free. The trade-off runs the other way too: "
         "GraphRAG's summarisation answers corpus-wide questions this system "
         "cannot. The choice, throughout, was not the best component per task "
         "but the best system one engineer can operate inside a data boundary: "
         "one database, five complementary lanes, everything auditable in one "
         "place.")


def project_chapter(doc: docx.document.Document) -> None:
    heading(doc, "The Project: Problem, Stakeholders, Approach", 1)

    heading(doc, "5.1 Problem", 2)
    body(doc,
         "Engineers were building personal Claude helpers and re-pasting internal "
         "documents across chats: no shared source of truth, confidential material "
         "in personal accounts, and every helper rebuilding the same context. An "
         "internal usage dashboard in January 2026 made the cost visible to "
         "management; I saw those figures but cannot reproduce them, so they are "
         "described rather than quoted. The mechanism does not depend on them: "
         "agents ran at very large context sizes, where answer quality degrades in "
         "the way Liu et al. (2024) describe as lost in the middle. Constraints: no "
         "leakage to third parties, real token cost, GDPR, one intern, an internship "
         "timeframe.")

    heading(doc, "5.2 Stakeholders and their needs", 2)
    body(doc,
         "Remco Dekkers, my supervisor, wanted all internal knowledge in one "
         "place, and wanted that place to be fast and able to connect what it "
         "holds: not just finding the document that mentions a system, but "
         "following the relations around it, which system belongs to which team, "
         "which incidents touched it, the way people do when they know a "
         "codebase. That second wish is why the Apache AGE graph sits in the "
         "design as a relational layer over the corpus, and not only a vector "
         "index. Engineers using Claude Code daily needed fast, accurate answers "
         "without re-feeding context every session. Carlo Palinckx needed nothing "
         "to ship with critical vulnerabilities, and legal needed no third-party "
         "data path without review. The local-first default is the point where "
         "those needs stop conflicting.")

    heading(doc, "5.3 Approach and alternatives", 2)
    body(doc,
         "A self-hosted RAG layer over MCP, with everything in one Postgres: a "
         "pure vector store fails on tokenised identifiers, full-text alone "
         "fails on semantic queries, and five fused lanes cover each other's "
         "blind spots. Chapter 4.4 weighs the named alternatives. The work "
         "followed the company's Scrum cadence with the before-and-after token "
         "comparison agreed with Remco Dekkers as the success metric, at a moment "
         "when the company had broad AI adoption and no central register of it.")


def methods_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Methods, Tools, And Execution", 1)

    heading(doc, "6.1 Stack and process", 2)
    body(doc,
         "Python 3.12 with FastAPI and asyncpg on PostgreSQL 16 with pgvector and "
         "Apache AGE; local ML via Ollama, GLiNER and an optional bge reranker; an "
         "opt-in Voyage cloud path. Code lives in the company GitHub organisation "
         "with squash-merged feature branches and GitHub Actions building, testing "
         "and publishing the containers on every push.")

    heading(doc, "6.2 Decisions made along the way", 2)
    body(doc,
         "Two adaptations mattered. The reranker went off by default after "
         "measurement: 500 to 1,500 ms of CPU latency for a 10 to 20 percent "
         "precision gain the fused lanes mostly already delivered. And a fifth, "
         "literal lane was added when identifier queries failed in testing. At an "
         "internal hackathon I chained the tool with the Jira and Confluence MCPs "
         "into one orchestrator, which is where senior developers asked to adopt it.")

    heading(doc, "6.3 What was observed on placement", 2)
    body(doc,
         "These figures were observed on company systems I no longer have access "
         "to, and are recorded as observations, not as numbers I can still "
         "substantiate. Agent runs without the tool were sometimes very heavy, "
         "whole documents re-pasted into context turn after turn, and they burned "
         "through the shared API usage allowance quickly, which is what put the "
         "problem on management's radar in the first place. A response from the "
         "tool, by contrast, was usually under 1,000 tokens and in my observation "
         "never much above 5,000, because it returns chunks rather than documents "
         "and the orchestrator stops re-explaining context every turn. Wall-clock "
         "per query fell from about five minutes to under two. The source of "
         "truth became one Postgres instance answering every engineer "
         "identically, with an audit row per call. The reproducible counterparts "
         "to these observations are measured in Chapters 8 and 13.")


def deliverables_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Deliverables And Value", 1)
    bullets(doc, [
        "memory-service: the retrieval engine, FastAPI on Postgres 16 with pgvector "
        "and Apache AGE, local-first, complete.",
        "MCP server: ten tools over Streamable HTTP, reachable from Claude Code, "
        "Claude Desktop and Cursor.",
        "Opt-in Voyage embedding variant behind a single environment switch.",
        "Upload portal, admin dashboard with provenance and audit views, and a "
        "github-sync worker keeping the corpus fresh.",
        "Documentation set, smoke tests and operational scripts.",
    ])
    body(doc,
         "The value to Basic-Fit, stated as observations from the placement: one "
         "internal source of truth instead of pasted fragments, no confidential "
         "plans in personal chats, a large observed reduction in tokens per query, "
         "runs of minutes reduced to under two, and an audit trail per call. The "
         "adoption signal was pull rather than mandate: senior developers asked for "
         "it after the hackathon.")


def results_chapter(doc: docx.document.Document, lanes: dict, before: dict,
                    after: dict) -> None:
    heading(doc, "Results And Evaluation", 1)

    heading(doc, "8.1 What replaced the withdrawn figure", 2)
    body(doc,
         "The first version reported an accuracy figure that rested on a handful "
         "of hand-run queries: unfalsifiable, and contradicted by its own "
         "limitations section. This chapter replaces it with two benchmarks. MS "
         "MARCO, public and human-judged, makes the numbers comparable to published "
         "work. But a public dataset has been read by the models being tested, so a "
         "correct answer may come from memory. The second benchmark removes that "
         "ambiguity: 135,388 generated documents about an invented company whose "
         "names and values appear in no public source, where a correct answer can "
         "only be explained by retrieval.")

    heading(doc, "8.2 Contribution of each retrieval lane", 2)
    figure(doc, "fig-lane-ablation.png",
           "Figure 2. Retrieval quality per lane on 200 labelled queries with published "
           "relevance judgements. Fusion outperforms the strongest single lane.")
    table(doc, ["Lane", "Recall@10", "nDCG@10", "MRR@10", "Latency"],
          [[label, f"{lanes[k]['recall@10']:.3f}", f"{lanes[k]['ndcg@10']:.3f}",
            f"{lanes[k]['mrr@10']:.3f}", f"{lanes[k].get('mean_latency_ms', 0):.0f} ms"]
           for k, label in [("fused", "Fused (all lanes)"), ("vector_only", "Vector only"),
                            ("graph_only", "Graph only"), ("lexical_only", "Lexical only"),
                            ("literal_only", "Literal only"), ("fuzzy_only", "Fuzzy only")]],
          "Table 2. The same measurement as Figure 2, in full. 200 queries per configuration.")
    body(doc,
         f"Fusion reaches Recall@10 of {lanes['fused']['recall@10']:.3f} against "
         f"{lanes['vector_only']['recall@10']:.3f} for the best single lane, which is "
         "the claim the architecture rests on, tested rather than asserted. The "
         "fuzzy lane scores zero because this query set contains no misspellings; "
         "reporting that zero is more honest than omitting the lane.")

    heading(doc, "8.3 A defect the benchmark found", 2)
    body(doc,
         "Building the closed-world benchmark immediately exposed a defect neither "
         "the public benchmark nor manual testing had revealed: identifier questions "
         "failed even though the exact-match lanes ranked the right document first "
         "in isolation. The cause sat in fusion. A semantic-similarity bonus was "
         "added only to documents the vector lane returned, so a missing similarity "
         "was treated as zero, the worst possible score, when it means unknown. The "
         "bonus was large enough that any vector-lane document outranked every "
         "document the vector lane missed, silently disabling two of the five "
         "lanes. Scoring unknowns at the mean of the known similarities restored "
         "the balance.")
    figure(doc, "fig-before-after.png",
           "Figure 3. Measured effect of the fusion fix on 300 closed-world questions, same "
           "questions and same random seed before and after.")
    table(doc, ["Metric", "Before", "After", "Change"],
          [[label, f"{before[k]:.3f}", f"{after[k]:.3f}", f"+{after[k] - before[k]:.3f}"]
           for k, label in [("recall@1", "Recall@1"), ("recall@5", "Recall@5"),
                            ("recall@10", "Recall@10"), ("mrr", "MRR@10"),
                            ("answer_coverage", "Answer coverage")]],
          "Table 3. The same measurement as Figure 3, in full.")
    body(doc,
         "The public benchmark never surfaced this because there the correct passage "
         "is usually also a strong semantic match, so the defect hid behind good "
         "scores. That is the clearest argument for building the closed-world "
         "corpus. Figure 4 shows the same fix broken down by question type: "
         "identifier questions gained substantially, a few semantics-leaning "
         "categories gave a little ground, a trade rather than a free gain.")
    figure(doc, "fig-coverage-by-kind.png",
           "Figure 4. Answer coverage per question type before and after the fix. Identifier "
           "questions gained; some categories that lean on semantics gave ground.")

    heading(doc, "8.4 Honest reading of these numbers", 2)
    body(doc,
         f"Answer coverage of {after['answer_coverage']:.3f} means the system fails "
         "to surface the answer for roughly two questions in five on the "
         "closed-world set, which is deliberately hard: tens of thousands of "
         "near-identical documents and answers that cannot be guessed. The public "
         f"benchmark scores far higher at Recall@10 of "
         f"{lanes['fused']['recall@10']:.3f}. Neither number alone describes the "
         "system; the pair does. Both carry bootstrap 95 percent confidence "
         "intervals, because a point estimate on a few hundred questions invites "
         "reading noise as signal.")

    heading(doc, "8.5 The dashboards", 2)
    body(doc,
         "Figure 5 is the evaluation dashboard, generated from the committed "
         "evaluation artifacts so the numbers can be inspected without the "
         "deployment. Figure 6 is the administrative dashboard of the reference "
         "implementation, with live graph counts and the audit log that the "
         "data-protection analysis in Chapter 3 depends on. It is a rebuilt "
         "variant, narrower than the one delivered to the company and partly "
         "unfinished; it is shown because it runs, which the original cannot be.")
    figure(doc, "dashboard-evaluation.png",
           "Figure 5. Evaluation dashboard, generated from the committed evaluation runs.")
    figure(doc, "dashboard-live.png",
           "Figure 6. The administrative dashboard of the rebuilt reference "
           "implementation, not the dashboard delivered to the company.", width=5.6)


def verification_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Verification And Reproduction", 1)

    heading(doc, "9.1 Why a rebuilt reference implementation", 2)
    body(doc,
         "The placement system is Basic-Fit property and contains company data, so "
         "it cannot be handed to the university. Rather than ask for trust, I "
         "rebuilt the system independently as a clean reference implementation: no "
         "company code, no company data, corpus generated from a seed. "
         "Architecture, lanes and evaluation harness match the original; only the "
         "data and embedding provider differ. That is what makes Chapter 8 "
         "checkable rather than asserted.")

    heading(doc, "9.2 Reproducing the results", 2)
    bullets(doc, [
        "docker compose up -d, brings up Postgres with pgvector and Apache AGE, and "
        "the service.",
        "bash scripts/smoke.sh, end-to-end checks of database, extensions, "
        "authentication, ingest and search.",
        "python -m synthcorp.build --out data/ostraveen --scale 200, regenerates the "
        "corpus and question set byte for byte.",
        "python scripts/ingest_ostraveen.py --dir data/ostraveen, loads and embeds it.",
        "python scripts/eval_ostraveen.py --n 300, reproduces Figure 2.",
        "python eval/make_portfolio_figures.py, regenerates every figure.",
    ])
    body(doc,
         "The generator is deterministic and idempotent, and before writing anything "
         "it verifies that every answer is present in the document that carries it; "
         "on the first run those checks caught 201 real defects. The repository also "
         "contains what the first version of this report only described: a CI workflow running "
         "lint, types, 90 offline unit tests and a container smoke test on every "
         "push, a regression test for the fusion defect verified to fail against the "
         "old implementation, per-run evaluation artifacts, and a drift gate that "
         "fails the build when quality drops below the committed baseline. The code "
         "is public at github.com/JeremyvanGorp232189/smg-reference. The evaluation "
         "dataset is handed in alongside this report as an archive, with every "
         "shard pinned by sha256 in its manifest; its MS MARCO subset may not be "
         "redistributed publicly under the dataset licence, and the closed-world "
         "corpus needs no archive at all, since it regenerates byte for byte from "
         "one command.")

    heading(doc, "9.3 The deployed instance", 2)
    body(doc,
         "Everything measured here runs on a virtual server rented for the purpose "
         "at my own expense: 8 GB of memory, Ubuntu 24.04, the full corpus with its "
         "vector, full-text, trigram and graph indexes. A system whose point is "
         "latency has to be measured somewhere that stays on. The stack is Docker "
         "Compose behind a Traefik reverse proxy, both deliberate: Docker makes the "
         "deployment a file rather than a procedure, and Traefik terminates TLS and "
         "owns ports 80 and 443 so the database and API bind to loopback only. "
         "Docker publishes ports past the host firewall, so not listening publicly "
         "is the only reliable protection; every request that does arrive passes "
         "the bearer-token check and lands in the audit log. The expense is a "
         "modest monthly fee rather than a per-query API bill, which is the point "
         "of the architecture.")


def limitations_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Limitations And Next Steps", 1)
    body(doc,
         "On placement the evaluation was qualitative plus token and time "
         "measurement; the labelled benchmark now exists but only for the rebuilt "
         "system. Ingestion stores names verbatim, acceptable local-first but not "
         "for the cloud variant without redaction. The Voyage variant lets a vendor "
         "silently change embedding behaviour. Reranker and HyDE remain off by "
         "default on measured latency grounds. Postgres runs single-node. The "
         "comparison baseline is paste-into-Claude, not other retrieval "
         "architectures.")
    body(doc,
         "Next steps for a successor: PII redaction at ingestion, a named owner in "
         "IT Development, registration in a future AI Tool Register, periodic "
         "re-embeds as the corpus grows, and a corpus validator for stale or "
         "duplicate content. The project is documented, containerised and free of "
         "external dependencies to renew, which is what makes it ownable beyond my "
         "placement.")


def reflection_chapter(doc: docx.document.Document) -> None:
    heading(doc, "Reflection And Personal Development", 1)

    heading(doc, "11.1 Chasing a moving target", 2)
    body(doc,
         "The hardest thing was not technical; it was the pace of AI. My first "
         "brief, an SQL agent, was made redundant when Claude shipped the "
         "capability natively. The second, an API endpoint wrapper, met the same "
         "fate through MCP. The third landed: a memory layer whose value is "
         "structural, one source of truth, local-first, audited, rather than a "
         "feature racing the model's own roadmap. Build the things that compound, "
         "not the things that compete.")

    heading(doc, "11.2 What holds up, and what I learned", 2)
    body(doc,
         "Stage Memory Graph stayed solid: five fused lanes, an entity graph in the "
         "same Postgres, an audit log per call. What I claim for it now is narrower "
         "than in the first version: the accuracy figure is withdrawn and "
         "replaced by a lower, rerunnable measurement in Chapter 8. Learning to "
         "prefer the smaller defensible number over the larger indefensible one is "
         "the most useful thing this placement taught me. Skills moved from "
         "theoretical to shipped: retrieval end-to-end, Postgres extensions "
         "including AGE and HNSW indexing, production discipline with CI and smoke "
         "tests, security designed in from day one, and seeing how a large "
         "organisation actually decides.")

    heading(doc, "11.3 Future goals", 2)
    body(doc,
         "Three goals build directly on this placement. I want to take a "
         "retrieval system from qualitative evaluation to ranking-trained, with a "
         "labelled set and learning-to-rank methods such as LambdaMART (Burges, "
         "2010), because the evaluation gap was the weakest part of my own work "
         "here. I want to operate this same design at multi-node scale, since "
         "single-node Postgres is where my current knowledge stops. And I want to "
         "lead a blameless postmortem on a system I own end to end, instead of "
         "only reading the ones other people wrote. Under all three sits the "
         "skill my two scrapped prototypes taught me: deciding what not to "
         "build, and deciding it earlier.")

    heading(doc, "11.4 Responding to the assessment", 2)
    body(doc,
         "The first submission scored 5.275, with two sections at 2 out of 10, "
         "both about evidence rather than about the work itself. Reading that "
         "stung, and it was right. I had assumed that describing engineering "
         "carefully is the same as demonstrating it, so I wrote about my tests "
         "and my deployment instead of showing them, and I reported a self-test "
         "accuracy figure while admitting three pages later that no benchmark "
         "existed. I also read my company review selectively: Remco's final "
         "review was lower than his mid-placement one, and my first submission "
         "quoted the compliments and stepped past the decline.")
    body(doc,
         "He was right about the pattern underneath it: I worked heads-down and "
         "treated asking for help as failure instead of as part of the job. That "
         "is the main thing I want to do differently in upcoming internships and "
         "work experience. This version of the portfolio shows the other lesson "
         "in practice: fewer claims, and every claim backed by a measurement that "
         "can be rerun.")


def questions_chapter(doc: docx.document.Document, questions: list[dict]) -> None:
    heading(doc, "Worked Examples", 1)
    body(doc,
         "Ten questions put to the running system, so a reader can judge output "
         "rather than only averages. None of these answers exist in any public "
         "source; every name and value belongs to the invented company of Chapter "
         "8, so a model without retrieval cannot produce them. The competing "
         "documents column counts the near-identical documents the right one had "
         "to be found among.")

    rows = []
    for i, q in enumerate(questions, 1):
        rows.append([
            str(i),
            q["question"],
            q["answer"][:44] + ("..." if len(q["answer"]) > 44 else ""),
            f"{q['lookalikes']:,}",
        ])
    table(doc, ["#", "Question", "Expected answer", "Competing documents"], rows,
          "Table 4. Ten questions with their verified answers, checked against the "
          "documents that support them.")

    body(doc,
         "The evidence for each question, one screenshot per run, is in Chapter "
         "13.3, where the two runs sit side by side.")


def agent_comparison_chapter(doc: docx.document.Document,
                             questions: list[dict]) -> None:
    heading(doc, "Agent With And Without Retrieval", 1)
    body(doc,
         "The clearest demonstration is the same ten questions put to an agent "
         "twice: once with the corpus to read for itself, once with the retrieval "
         "tool attached. This comparison runs on the invented corpus so anyone can "
         "repeat it; it demonstrates the mechanism rather than reproducing the "
         "production figures of Chapter 7, which, as Chapter 2 sets out, no longer "
         "have a system behind them that I can access.")

    heading(doc, "13.1 How the two runs were produced", 2)
    body(doc,
         "Both runs use the same model, pinned to a dated snapshot, and the same "
         "ten questions of Chapter 12 in the same order. One variable separates "
         "them: whether a retrieval tool is reachable.")
    bullets(doc, [
        "Register once: claude mcp add smg --scope user --transport http <url>/mcp "
        "--header \"Authorization: Bearer <token>\".",
        "With retrieval: claude --model claude-haiku-4-5-20251001",
        "Without: claude --model claude-haiku-4-5-20251001 --strict-mcp-config "
        "--mcp-config '{\"mcpServers\":{}}' --add-dir <corpus directory>",
    ])
    body(doc,
         "The second command ignores the stored configuration for that session "
         "only, so the registration stays identical between runs, and mounts the "
         "corpus directory so the agent can still read the documents with its "
         "file tools; the difference under test is the index, not access to the "
         "data. Haiku is chosen "
         "deliberately: a retrieval layer that lets the cheapest model answer "
         "questions it otherwise cannot is a stronger result than one that helps a "
         "large model marginally.")

    heading(doc, "13.2 Without the retrieval tool", 2)
    body(doc,
         "The corpus is roughly 157 times larger than what the model can take in "
         "at once, so pasting it into the context is not an option; the agent "
         "searches the mounted directory with ordinary file tools. Three conditions keep the run honest: the index files holding the "
         "answer key were moved out for the duration, the session started outside "
         "the repository where the question set is committed, and any single shell "
         "command still running after ten minutes was terminated, a working "
         "session rather than an unbounded batch job. The preamble differs from "
         "13.3 only where the setup differs.")
    body(doc,
         "The run itself was more interesting than a clean sweep for either side. "
         "Seven of the ten questions were answered correctly through file search "
         "alone, mostly by grepping the identifier the question names. Three were "
         "not: their searches ran past ten minutes and were cut off, despite the "
         "corpus sitting prepared in one local directory, a friendlier start than "
         "any real document collection. Lexical search on a mounted directory is "
         "itself a form of retrieval, and an honest comparison says so; what it "
         "lacks is the index that makes the cost predictable. With the tool the "
         "worst question took thirteen seconds; without it the worst three never "
         "finished.")

    heading(doc, "13.3 The two runs, question by question", 2)
    body(doc,
         "Both runs for each question, with the measured duration. The with-tool "
         "screenshot comes first, the without-tool screenshot under it.")
    for i, (q, run) in enumerate(zip(questions, RUNS, strict=True), 1):
        with_n, without_n, with_label, without_label = run
        start = sum(r[0] + r[1] for r in RUNS[:i - 1])
        banner(doc, f"QUESTION {i}. {q['question']}", "1F3864", size=12)
        banner(doc, f"WITH THE TOOL: {with_label}", "1A7F37", size=10)
        for k in range(with_n):
            figure_plain(doc, f"run/shot-{start + k + 1:02d}.png")
        banner(doc, f"WITHOUT THE TOOL: {without_label}", "C05019", size=10)
        for k in range(without_n):
            figure_plain(doc, f"run/shot-{start + with_n + k + 1:02d}.png")

    heading(doc, "13.4 What the comparison shows and leaves out", 2)
    body(doc,
         "Time first, because time is what a user feels. With the tool the ten "
         "questions took 3 to 13 seconds, median 7.5. Without it, the seven that "
         "finished ranged from 2 seconds to over 7 minutes, and three never "
         "finished. Accuracy second: ten of ten against seven of ten. The two "
         "questions that were faster without the tool are the honest part of the "
         "table: when a search on an identifier hits at once, nothing beats it. "
         "The tool's value is that its cost is bounded whether or not that lucky "
         "path exists. Table 5 lines the runs up per question. Measured "
         "mechanically, a single literal query on these ten finds seven; one "
         "follow-up query, the kind an agent makes without being told, finds all "
         "ten, so the reformulation the agent contributes is part of how the "
         "system reaches its score. The harness that shows this ships in the "
         "repository.")
    winners = ["With tool", "With tool", "With tool", "Without tool",
               "With tool", "With tool", "Even", "With tool", "Without tool",
               "With tool"]
    rows = []
    for i, (q, run, winner) in enumerate(zip(questions, RUNS, winners,
                                             strict=True), 1):
        rows.append([
            str(i),
            q["question"][:48] + ("..." if len(q["question"]) > 48 else ""),
            run[2], run[3], winner,
        ])
    table(doc,
          ["#", "Question", "With retrieval", "Without retrieval", "Winner"],
          rows,
          "Table 5. The two runs per question, durations as measured. With the "
          "tool: ten of ten correct, 3 to 13 seconds. Without: seven of ten "
          "correct, three cut off past ten minutes; two questions were faster "
          "without because a single grep on the identifier happened to hit.")
    body(doc,
         "Even so, the comparison is generous to the side without retrieval. Here "
         "every document already sits in one prepared collection, known to contain "
         "the answer; in real work the documents must be found first, under "
         "unhelpful names, in duplicate drafts, attached to tickets, or uploaded "
         "unread just to see whether they were the right file. The search that "
         "precedes the reading is real work and absent from both columns, so the "
         "measured gap is a floor, not an estimate of the saving.")



# Entries added or updated after checking the sources in August 2026. The Liu
# reference replaces the arXiv preprint carried from the first version: the
# paper has since been published in TACL, and citing the preprint when the
# journal version exists is exactly the kind of staleness a reader checks.
ADDITIONAL_REFERENCES: list[str] = [
    "Edge, D., Trinh, H., Cheng, N., Bradley, J., Chao, A., Mody, A., Truitt, "
    "S., Metropolitansky, D., Ness, R. O., & Larson, J. (2024). From local to "
    "global: A Graph RAG approach to query-focused summarization "
    "(arXiv:2404.16130). arXiv. https://doi.org/10.48550/arXiv.2404.16130",
    "Gao, Y., Xiong, Y., Gao, X., Jia, K., Pan, J., Bi, Y., Dai, Y., Sun, J., "
    "Guo, Q., Wang, M., & Wang, H. (2023). Retrieval-augmented generation for "
    "large language models: A survey (arXiv:2312.10997). arXiv. "
    "https://doi.org/10.48550/arXiv.2312.10997",
    "Liu, N. F., Lin, K., Hewitt, J., Paranjape, A., Bevilacqua, M., Petroni, "
    "F., & Liang, P. (2024). Lost in the middle: How language models use long "
    "contexts. Transactions of the Association for Computational Linguistics, "
    "12, 157-173. https://doi.org/10.1162/tacl_a_00638",
]

# Carried entries superseded by an ADDITIONAL_REFERENCES entry.
REPLACED_REFERENCES: tuple[str, ...] = ("Liu, N",)


def references(doc: docx.document.Document, paras: list[str]) -> None:
    """Only the works the condensed text still cites."""
    doc.add_page_break()
    heading(doc, "References", 1)
    cited_text = " ".join(_WORDS)
    entries = []
    for i in range(79, 102):
        entry = paras[i].strip()
        if not entry or entry.startswith(REPLACED_REFERENCES):
            continue
        key = entry.split(",")[0].split("(")[0].strip()
        surname = key.split()[0].rstrip(".,")
        year = re.search(r"\((\d{4})\)", entry)
        # Cited means the surname appears with that year nearby, so two works
        # by the same first author are told apart instead of riding along.
        cited = year and re.search(
            re.escape(surname) + r".{0,60}?" + year.group(1), cited_text,
            re.DOTALL)
        if cited:
            entries.append(entry)
    entries.extend(ADDITIONAL_REFERENCES)
    for entry in sorted(entries, key=str.lower):
        para = doc.add_paragraph(entry)
        para.paragraph_format.space_after = Pt(6)
    print(f"references kept: {len(entries)}")


def add_reference_words(doc: docx.document.Document) -> int:
    return sum(len(p.text.split()) for p in doc.paragraphs)


def main() -> None:
    paras = json.loads(SRC.read_text(encoding="utf-8"))
    results = Path("eval/results")
    lanes = json.loads((results / "baseline.json").read_text(encoding="utf-8"))
    before = json.loads((results / "ostraveen-before-fusion-fix.json").read_text("utf-8"))
    after = json.loads((results / "ostraveen.json").read_text("utf-8"))
    questions = json.loads(
        Path("eval/goldset/hard10.json").read_text(encoding="utf-8"))

    doc = docx.Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    # Fields (TOC, Page N of M) store their last calculated result, so a longer
    # or shorter rebuild leaves stale totals until Word repaginates. This flag
    # makes Word refresh every field the moment the document opens.
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    doc.settings.element.append(update)

    add_page_numbers(doc)
    title_page(doc)
    abstract(doc, before, after, lanes)
    contents(doc)

    company_chapter(doc)
    provenance_chapter(doc)
    ethics_chapter(doc)
    research_chapter(doc)
    project_chapter(doc)
    methods_chapter(doc)
    deliverables_chapter(doc)
    results_chapter(doc, lanes, before, after)
    verification_chapter(doc)
    limitations_chapter(doc)
    reflection_chapter(doc)
    questions_chapter(doc, questions)
    agent_comparison_chapter(doc, questions)
    references(doc, paras)

    total = word_total()
    print(f"body words (incl. tables, captions, placeholders): {total}")
    if total > WORD_LIMIT:
        raise SystemExit(f"over the {WORD_LIMIT}-word limit by {total - WORD_LIMIT}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"{OUT}  {OUT.stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
