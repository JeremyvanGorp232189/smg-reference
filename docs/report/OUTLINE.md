# Portfolio resubmission - structure and evidence hooks

Skeleton for the rewritten placement portfolio. Fixes every C7 structural
point from the assessment; each results section names the committed artifact
it renders. Items marked [JVG] need personal input; everything else can be
assembled from the existing report plus this repository.

## Front matter (was missing entirely)

1. Title page: title, student name + number, company, supervisor, mentor,
   date, "Resubmission" marked honestly
2. Abstract (~200 words): problem, approach, measured outcome (use the
   baseline numbers, never a percentage without a source), one-line
   verification statement ("all results reproduce from a reference
   repository provided to the assessor")
3. Table of contents, list of figures, list of tables

## Chapter order (content largely exists; restructure, do not rewrite)

1. Company and project context - keep, tighten by ~30%
2. Ethics and legal - keep; replace self-asserted conclusions with the
   DPO/legal confirmation [JVG: request the confirmation, quote with date]
3. Research and theory - keep; re-verify EVERY citation against its source
   [JVG: half a day with the reference list]; add pgvector#588 and
   Cormack et al. where the implementation applies them
4. The project: problem, stakeholders, approach - keep
5. Methods and execution - keep prose, add pointers: CI badge + Actions
   history, test suite, smoke checks, GHCR images (screenshots as figures)
6. **Results and verification - REPLACE with the new chapter**
   (CHAPTER-VERIFICATION.md in this directory)
7. Reflection - keep the honest tone; ADD explicit treatment of the final
   company review (6.4; communication 2/5, collaboration 2/5): name it,
   link it to the supervisor's remark about sharing work earlier, describe
   the changed behavior (this repo is built in the open, commit by commit)
   [JVG: personal voice required]
8. References - APA7, at the END of the document (they sat mid-document)

## Figures to include (all exist in eval/results/ or reproduce in minutes)

- fig 1: architecture diagram (redraw the original, unchanged design)
- fig 2: ablation quality chart (graph lane active) -
  eval/results/20260707-122541/ablation_quality.png
- fig 3: latency chart - same run, ablation_latency.png
- fig 4: keyless vs embedded comparison (two runs, same corpus) - table
- fig 5: CI pipeline screenshot (Actions tab, all green)
- fig 6: dashboard screenshot (audit log + lane attribution visible)
- table 1: baseline ablation (README table)
- table 2: MMR ablation (20260706-003919)

## Rules for the rewrite

- Every number cites a committed artifact (run directory + file)
- No unsourced percentages; the old self-tested accuracy claim is gone everywhere
- Replace "approximately X" prose with the measured table value
- Being honest about limitations scores; hiding them cost the first attempt
- Keep sentences short. No em-dashes.
