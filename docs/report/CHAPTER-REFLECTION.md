# Chapter 7 - Reflection (skeleton with evidence anchors)

> This chapter needs your personal voice. The structure, the facts and the
> evidence anchors are laid out below; the [JVG] blocks are where you write
> in the first person. Keep sentences short, no em-dashes, and do not soften
> the two scores of 2 out of 5. Assessors reward a student who owns the
> failure over one who explains it away.

## 7.1 Naming the reviews honestly

The mid-placement review scored 8.2. The final company review scored 6.4,
with communication at 2 out of 5 and collaboration at 2 out of 5. Both
numbers are stated here without softening, because the first portfolio did
not: it leaned on the mid-placement score and passed over the final one, and
the assessment was right to call that out.

[JVG: two or three sentences in your own voice on how it felt to receive the
6.4 after the 8.2, and what you now think it was telling you. Honest, not
defensive.]

## 7.2 What the supervisor was actually saying

Company supervisor Remco Dekkers' remark was that sharing the work earlier and
more visibly would have helped the team adopt it. Read at the time as a
communication style comment; read now, it is a working-practice comment. A
system that only its author can see or verify is a system the team cannot
build on, however good it is.

[JVG: one honest paragraph. What did "sharing more" actually mean in your
day-to-day during the placement, and where specifically did you fall short?
Name a concrete moment. This is the paragraph the assessor is looking for.]

## 7.3 What changed, with evidence

The behaviour that drew the 2 out of 5 is the behaviour this resubmission was
built to disprove, not with a promise but with an artifact. The reference
implementation was built entirely in the open and is inspectable by anyone
the assessor grants access to:

- 91 commits over three days, each with its reasoning in the message, so the
  decision trail is readable rather than hidden in a finished result.
- 82 green continuous-integration runs: every change is linted, type-checked,
  tested and smoke-tested in public before it lands.
- Over 80 automated tests and a 20-plus-check smoke suite that anyone can run.
- A live dashboard that exposes the system's own behaviour (per-call audit
  log, per-hit lane attribution) to any viewer, and a runbook that lets the
  assessor reproduce every reported number from a clean clone in about ten
  minutes.

Working visibly is the default here, not an afterthought. The verifiability
the first attempt lacked and this one supplies is the same thing the
supervisor asked for, expressed as engineering practice: make the work
legible to others as you go.

[JVG: one concrete example, in your own words, of a moment during or after the
placement where you changed how you work because of this feedback. A real
situation beats any claim. If the change happened while rebuilding this
system, say so plainly.]

## 7.4 What I would do differently, and next

[JVG: one honest paragraph. Not "I would communicate more" in the abstract,
but concretely: in the first month of the next role, what does proactive
sharing look like for you? A weekly demo, a public branch, a short written
update, a specific cadence. One or two concrete commitments, in your voice.]

## 7.5 On the technical growth

Beyond the soft-skill feedback, the placement and this resubmission grew
specific technical judgement worth naming briefly: reading and applying
primary sources (pgvector's index-build guidance, Cormack et al. on rank
fusion), measuring honestly including confidence intervals and negative
results, and knowing when not to ship a change the data shows will not help.

[JVG: optional, two sentences, only if it reads as genuine and not as
padding. What is one thing you can do now that you could not at the start of
the placement?]
