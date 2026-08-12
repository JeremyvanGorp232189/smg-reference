# Assessment feedback -> evidence map

Working document for the portfolio resubmission: every point from the first
assessment, and the verifiable artifact in this repository that answers it.
Use this as the skeleton for the report's verification chapter.

## B5 - Execution and Methods ("described but not supported with evidence")

| Feedback | Evidence |
|---|---|
| "CI/CD described, not shown" | `.github/workflows/ci.yml`: ruff, mypy, 29 unit tests, full stack build, 16-check smoke, image publish to GHCR. Every run green in the Actions tab; link runs in the report. |
| "testing described, not shown" | `memory-service/tests/` (RRF math, entity boost, MMR, query prep, chunker, embedding cache, MCP protocol, IR metrics) + `scripts/smoke.sh` end-to-end. |
| "deployment described, not shown" | `docker-compose.prod.yml` (GHCR pull-based), `docs/DEPLOY.md`, Caddy TLS + Cloudflare tunnel profiles, live VPS endpoint for the assessor. |
| "no way to verify transparency/robustness" | `docs/RUNBOOK.md`: clone -> compose up -> make eval in ~10 minutes; every claim maps to a file or a reproducible command. |

## B6 - Outcomes and Relevance ("claims, not evidence")

| Feedback | Evidence |
|---|---|
| "accuracy rests on a self-test" | MS MARCO qrels: independent, public relevance labels. `eval/run_eval.py` computes Recall@5/10, MRR@10, nDCG@10 against them. |
| "before-and-after with labelled queries scored" | Committed eval runs in `eval/results/`: keyless (fusion 0.82 R@10) vs embedded (1.00 R@10) on the identical corpus and query set; 200k baseline run supersedes both. |
| "no formal comparison of alternatives" | Per-lane ablation in every eval run: vector-only vs lexical-only vs fuzzy vs literal vs graph vs fused - the design's fusion claim is measured, not asserted. |
| Self-asserted accuracy claim | Replaced everywhere by standard IR metrics with committed raw per-query CSVs and the exact command + git SHA that produced them. |

## C7 - Professionalism ("results as prose, not figures")

| Feedback | Evidence |
|---|---|
| Results as prose | `eval/make_figures.py` renders ablation quality, latency (mean/p95) and payload-size charts from every run; PNGs committed next to metrics.json. |
| No verifiable structure | Report rewrite (separate track): title page, abstract, TOC, references at the end, every result as figure/table referencing a committed artifact. |

## A2/A3 - citations and legal conclusions

| Feedback | Action |
|---|---|
| "citations that do not match sources" | Re-verify every citation against its source during the rewrite; the reference implementation cites Cormack et al. (RRF), pgvector#588 (index-after-load) inline where the code applies them. |
| "legal conclusions self-asserted" | Have the DPO/legal contact confirm the GDPR/AI Act conclusions; quote the confirmation with date in the report. |

## C9 - engagement with the lower final review

Acknowledge the 6.4 final review explicitly (communication 2/5, collaboration
2/5), link it to the supervisor's remark about sharing work earlier, and show
the change in behavior: this repository is built in the open - every step is
a commit with a rationale, CI-verified, and reviewable by anyone with access.

## Honesty note for the report

State plainly: production code and corpus are Basic-Fit property, so this is
a clean-room reference implementation of the same architecture on an open,
labelled corpus. Same lanes, same fusion, same operational posture - built so
that every claim in the report is independently checkable.
