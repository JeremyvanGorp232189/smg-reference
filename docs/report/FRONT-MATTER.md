# Front matter drafts

## Title page fields

- Title: Stage Memory Graph: a self-hosted retrieval memory layer for AI
  assistants at Basic-Fit
- Subtitle: Placement portfolio, resubmission
- Student: [name], [student number]
- Programme: Applied Data Science & AI, Breda University of Applied Sciences
- Company: Basic-Fit Tech | Company supervisor: Remco Dekkers
- Mentor: Mohsen Davarynejad
- Date: [submission date]

## Abstract (draft, ~210 words)

Engineers at Basic-Fit were rebuilding the same context in every AI
assistant session, at 81,000 to 150,000 tokens per agent run, with no shared
source of truth. This placement designed and shipped Stage Memory Graph: a
self-hosted retrieval layer that lets any MCP-compatible assistant search
internal documentation through five parallel retrieval lanes (dense vector,
lexical, fuzzy, graph and literal) fused with reciprocal rank fusion, with
per-call audit logging and a local-first deployment that keeps confidential
data on company infrastructure.

Because the production system and corpus are company property and contain
confidential data, this resubmission adds a clean-room reference
implementation on an open corpus with independent relevance labels, so every
claim is reproducible without exposing that data. On 199,921 MS MARCO
passages and 200 judged queries, the fused configuration reaches Recall@10
of 0.984 and nDCG@10 of 0.927 (95% confidence interval [0.898, 0.954]),
exceeding every individual lane including dense retrieval alone (0.957 /
0.858). Each result names the committed run that produces it; a CI drift
gate guards retrieval quality on every change, and a runbook reproduces the
full result set from a clean clone. The report presents the architecture,
the measured results with their confidence intervals and limitations, and a
reflection on the placement including the company's final performance review.

## Table of contents (build the page numbers when the document is assembled)

1. Company and project context
2. Ethics and legal
3. Research and theory
4. The project: problem, stakeholders, approach
5. Methods and execution
6. Results and verification
7. Reflection
   References
   Appendices

## List of figures

- Figure 1. System architecture: five retrieval lanes, fusion, MCP surface
- Figure 2. Ablation quality by configuration (eval/results run)
- Figure 3. Latency by configuration (same run)
- Figure 4. Continuous-integration pipeline, all checks green (Actions tab)
- Figure 5. Dashboard: per-call audit log and per-hit lane attribution
- Figure 6. Knowledge-graph exploration: an entity, its typed relations and
  neighbours (from /graph/entity)

## List of tables

- Table 1. Retrieval quality per configuration, with 95% confidence intervals
  (baseline run, eval/results/20260707-122541)
- Table 2. HNSW index recall versus exact search across ef_search
  (docs/report/figures/index-recall.md)
- Table 3. Cosine-rerank weight sweep (report section 6.6)

## Reflection scaffold for C9 (personal voice required; structure below)

> Superseded by the fuller CHAPTER-REFLECTION.md in this directory; the four
> paragraphs below are the short form of that structure.

Paragraph 1 - name the review honestly. State the mid-placement review
(8.2) and the final review (6.4), including the two scores of 2 out of 5 on
communication and collaboration. No softening.

Paragraph 2 - connect it to the supervisor's words. Quote Remco's remark
that sharing the work more would have helped adoption. Acknowledge that the
first portfolio leaned on the positive review and passed over this one,
and that the assessment called that out correctly.

Paragraph 3 - what changed, with evidence. The reference implementation
was built in the open: every step is a commit with its reasoning, the
pipeline is CI-verified, the dashboard exposes the system's behavior to
anyone with access, and the assessor holds the keys. Working visibly is now
the default, not an afterthought. [JVG: add one concrete workplace example
of changed behavior, in your own words]

Paragraph 4 - forward goal. One sentence: what the next role's first month
of proactive sharing looks like, concretely.
