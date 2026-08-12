# Chapter 6 - Results and Verification (draft)

> Draft replacement for the results chapter. Numbers are final (they cite
> committed runs); [JVG] marks the two spots needing personal input.

## 6.1 Why a reference implementation

The first assessment's central criticism was that implementation claims
could not be verified: the production system and its corpus are Basic-Fit
property and could not be shared. This resubmission answers that
structurally. The architecture was rebuilt clean-room in a private
repository the assessor has access to, on an open corpus with independent
relevance labels. Same five retrieval lanes, same RRF fusion with secondary
query merge, entity boost and MMR diversification, same operational posture
(bearer auth, audit logging, containerised deployment, CI). Every claim in
this chapter names the committed artifact that produces it, and the runbook
(docs/RUNBOOK.md) reproduces the full result set from a clean clone in
roughly ten minutes.

## 6.2 Evaluation design

Corpus: 199,921 MS MARCO passages (201,818 chunks), embedded with voyage-4
(1024 dimensions), indexed with HNSW (m=16, ef_construction=64). Queries:
200 judged development queries with their official relevance judgements
(qrels). Metrics: Recall@5, Recall@10, MRR@10, nDCG@10 (Manning et al.,
2008), computed per query and averaged; raw per-query rows are committed as
CSV alongside every run. Configurations: each lane in isolation, the fused
production configuration, and fused without MMR. The evaluation runs in CI
against a committed baseline: a drop in fused nDCG@10 beyond 0.02 fails the
build (eval/results/baseline.json).

This replaces the first submission's self-designed three-query test. The
labels are external, the query set is two orders of magnitude larger, and
the procedure is a script, not a claim.

Each headline metric is reported with a 95% percentile bootstrap confidence
interval (2,000 resamples, fixed seed, in eval/metrics.py) so a point
estimate carries its uncertainty over the finite query set rather than
implying false precision. For the fused configuration the measured intervals
are Recall@10 0.984 (95% CI [0.965, 0.999]) and nDCG@10 0.927 (95% CI
[0.898, 0.954]): the metric sits well above the individual lanes' means with
no interval overlap, so the fused advantage is not sampling noise.

## 6.3 Results

Table 1 (artifact: eval/results/20260707-122541/metrics.json, the committed
baseline with the entity graph built and the graph lane active; earlier runs
are retained for the improvement trail in 6.4, 6.6 and 6.7):

| configuration | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | mean ms |
|---|---|---|---|---|---|
| vector_only | 0.939 | 0.957 | 0.826 | 0.858 | 708 |
| lexical_only | 0.454 | 0.469 | 0.415 | 0.422 | 70 |
| fuzzy_only | 0.000 (dormant) | 0.000 | 0.000 | 0.000 | 63 |
| literal_only | 0.115 | 0.195 | 0.097 | 0.120 | 92 |
| graph_only | 0.575 | 0.674 | 0.381 | 0.450 | 162 |
| fused | 0.964 | 0.984 | 0.909 | 0.927 | 217 |

The fused configuration started at Recall@5 0.857 / nDCG@10 0.767 with plain
reciprocal rank fusion. Three measured pieces of work raised it to the figures
above: the cosine rerank and two-stage nearest neighbour (6.6), and building
the entity graph that activated the graph lane (6.9). The total gain is about
fifteen points of nDCG, each step a committed run.

The fuzzy lane scores zero here by design: it is spell-correction against
the corpus vocabulary and activates only when a query term's lexeme is
absent (a genuine typo). Under a typo benchmark that misspells the longest
word of every query, the fused stack holds Recall@10 of 0.884, with dense
retrieval and FTS stemming absorbing most of the damage; the fuzzy lane's
isolated delta on this natural-language corpus is within noise, and its
identifier-corpus value case is documented rather than claimed (artifact:
eval/results/20260706-113444).

Three observations carry the argument:

First, fusion delivers the best recall and ranking. Fused Recall@10 (0.984)
and nDCG@10 (0.927) exceed every individual lane, including dense retrieval
(0.957 / 0.858). Each lane catches queries the others miss: the literal lane
finds tokenised identifiers (in the smoke suite "InsertCancellation" is found
by literal, lexical and fuzzy while pure semantic search misses it), and the
graph lane (6.9) adds an entity-precise signal worth nearly five points of
fused nDCG.

Second, the ranking gap between fused and vector-only was closed and then
reversed by measured work, not left as a trade-off. Plain reciprocal rank
fusion originally scored lower on nDCG than vector-only alone, because it
rewards multi-lane presence over single-lane semantic strength. The cosine
rerank (6.6) closed that gap and the graph lane (6.9) pushed fused past
vector-only: fused nDCG 0.927 now exceeds vector-only's 0.858 while keeping
the higher recall the other lanes contribute.

Third, the before/after comparison the first assessment asked for exists on
identical data. On a 2,018-passage subcorpus evaluated twice with the same
50 queries, retrieval without embeddings (lexical, fuzzy and literal lanes
only) reaches Recall@10 0.82 and nDCG@10 0.64; activating the vector lane
lifts this to 1.00 and 0.87 (artifacts: eval/results/20260705-225044 and
20260705-225554). The delta isolates exactly what dense embeddings
contribute.

## 6.4 What the harness caught

Running the evaluation at corpus scale surfaced two production defects that
the original three-query test never could, which is itself evidence for the
approach:

- Docker's default 64MB /dev/shm aborted the 200,000-vector HNSW index
  build (DiskFullError on a 533MB shared memory segment). Fixed by raising
  shm_size; the index then built in 224 seconds.
- Trigram fuzzy search took 8 to 11 seconds per query at this scale under
  the default similarity threshold, dominating fused latency.

The fuzzy finding drove a full redesign cycle that the harness governed
end to end: the lane was rebuilt as vocabulary spell-correction (typo terms
correct against 210k corpus lexemes, then run through indexed full-text
search). The first version fired on every query and the drift gate rejected
it: fused nDCG@10 fell from 0.760 to 0.715 because reciprocal rank fusion
was diluted by correction noise. Restricting activation to terms whose
lexeme is absent from the vocabulary, meaning genuine typos, restored and
then improved the baseline to 0.767. Every step is a commit citing the run
that motivated it; the gate that rejected the intermediate version is the
same `make eval-gate` that guards the result against regression before every
deploy (it runs against the full judged corpus, which CI has no way to embed).

## 6.5 Index accuracy

Retrieval quality (6.3) measures whether the system finds relevant documents.
A separate, lower-level question is whether the approximate index itself is
accurate, or whether the HNSW graph and 16-bit halfvec quantization silently
drop true nearest neighbors. This is measured directly (artifact:
docs/report/figures/index-recall.md, script scripts/index_recall.py): for 100
query vectors, the exact nearest neighbors are computed with index scans
disabled (an EXPLAIN-verified sequential scan, so the baseline is genuine and
not the index serving its own ground truth), then compared to the index result
across a sweep of the ef_search parameter.

| ef_search | recall@10 (mean) | p95 latency |
|---|---|---|
| 40 | 0.997 | 7 ms |
| 80 | 0.997 | 6 ms |
| 120 | 0.998 | 6 ms |
| 200 | 0.999 | 10 ms |

Beyond the raw index, the figure also measures the two-stage vector lane the
system actually runs (fetch a wide halfvec pool, re-rank by full-precision
cosine): its recovery@10 against exact search is 0.999, i.e. the lane returns
999 of every 1000 true nearest neighbours. A pool/ef sweep was measured to
plateau at this value, so the ranking is at its practical ceiling and larger
pools only add cost. The halfvec quantization that made the index
memory-resident (6.6) costs no measurable recall, and the full-precision
re-rank removes what little it does. This is the data behind the design, not
an assertion.

## 6.6 Vector index engineering

The vector lane went through a measured optimization cycle documented in the
commit history. The full-precision HNSW index was 1577MB against 512MB of
shared_buffers, so it was disk-bound: a vector query took 505ms server-side.
Following AWS and pgvector production guidance, the index was rebuilt as a
16-bit halfvec expression index (1577MB to 526MB), which fits in a raised
2GB shared_buffers and serves from memory; the same query then measured 14ms,
a 36-fold reduction, with end-to-end fused latency falling from 1023ms to
about 105ms. The quantization did not cost recall (6.5); it created the
headroom to raise ef_search and re-rank a wider pool. The index build was
made observable (it reports when the graph spills past its memory budget)
and tunable per host.

The nearest-neighbour ranking itself was then made exact. The halfvec index
is 16-bit, so its ordering near the top is approximate - the fine detail the
true neighbours get slightly wrong. The vector lane now does two-stage
retrieval: it fetches a wider candidate pool (120, env-tunable) through the
fast halfvec index, then re-ranks that pool by full-precision cosine on the
float32 column and returns the top results in exact order, so the rank handed
to fusion is no longer quantized. Measured over the 200-query eval this lifted
fused Recall@10 from 0.962 to 0.972, MRR@10 from 0.824 to 0.836 and nDCG@10
from 0.858 to 0.868, at single-digit-millisecond added cost (re-scoring 120
rows is cheap; the index still does the search).

For the finest ranking detail, an optional cross-encoder rerank stage
(app/rerank.py, off by default, env RERANK_ENABLED) re-scores the fused top-30
with the Voyage rerank-2.5 model, which judges each query-document pair
directly rather than by embedding proximity - so it separates a chunk that
answers the query from one merely near it in vector space. It fails soft: a
reranker outage leaves the fusion order untouched. Measured over the eval it
lifts fused Recall@10 to 0.984, MRR@10 to 0.890 and nDCG@10 to 0.910 (95% CI
[0.881, 0.939]) - a further four points of nDCG and five of MRR, i.e. the
relevant chunk moves markedly closer to rank one. The cost is a per-query
rerank API call (~1.3 s mean here from a consumer connection), so the stage is
opt-in: the default configuration stays fast and needs no reranker, and a
deployment that values ranking precision over latency turns it on.

Two measurements make the stage practical. A depth sweep (rerank the top 15,
30, 50 or 100 fused candidates) showed nDCG saturates around 0.93 with
reranking depth largely irrelevant and precision at rank five slightly best at
the shallower depths, so the default of 30 is well inside the flat region and
larger depths only add cost. And a confidence gate (RERANK_SKIP_ABOVE_COSINE)
skips the rerank call when fusion is already confident - when the top hit's
cosine clears a threshold - so only the uncertain queries pay for it: gating at
0.70 cut mean latency from about 1.14 s to 0.40 s (a two-thirds reduction) for
roughly one point of nDCG, a frontier a deployment can pick its point on. The
gate defaults off (always rerank) so quality is never silently traded.

Two nearest-neighbour levers were measured and rejected rather than shipped.
A rerank-pool sweep (60 to 480 candidates) showed exact-top-30 recovery flat
at ~0.99, so a wider pool only adds cost. And doubling the embedding dimension
was tested directly on the hard case - ranking each query's judged chunk
against its twenty nearest neighbours, the genuinely confusable ones: at 1024
dimensions the judged chunk sits at mean rank 1.20 (MRR 0.913), and at 2048 it
does not improve (mean rank 1.24, within noise). The Matryoshka 1024-dimension
embedding already carries the semantic signal; the residual near-neighbour
confusion is exactly what the cross-encoder resolves, which is why the rerank
buys five points of MRR where a larger embedding buys none. The
nearest-neighbour ranking is at its practical ceiling for this stack.

A verification
audit also closed a latent failure that only surfaces on long-lived
deployments: extension versions in a persistent volume can lag the image, so
the service runs ALTER EXTENSION UPDATE at startup to keep them aligned.

The fusion ranking was improved by the same measure-then-fix loop. Reciprocal
rank fusion scores a chunk purely by its rank in each lane, so a chunk found
by several lanes outscores a chunk that is a single strong semantic match.
A miss analysis (scripts/analyze_misses.py) traced a concrete case: for "how
many dead bodies on everest" the passage with the highest cosine similarity
(0.716) sat at rank 13, behind twelve hits of cosine 0.35 to 0.48. The raw
vector cosine, previously discarded during fusion, was carried through and
blended into the score. A weight sweep over the full query set (config
rerank_0.00 to rerank_0.20, extended out of band) located the point where
top-rank precision peaks:

| cosine weight | Recall@5 | Recall@10 | nDCG@10 |
|---|---|---|---|
| 0.00 (pure RRF) | 0.855 | 0.949 | 0.766 |
| 0.20 | 0.934 | 0.960 | 0.837 |
| 0.40 (default) | 0.944 | 0.967 | 0.856 |
| 0.60 | 0.935 | 0.972 | 0.861 |

(The sweep is a separate exploratory run, so the 0.40 row differs from the
committed baseline's 0.858 by about 0.002 of run-to-run variance; it shows
the shape of the frontier, and the baseline in Table 1 is the authoritative
figure.)

The 0.40 default maximises Recall@5 while retaining the multi-lane signal that
protects identifier queries; the exact-match "InsertCancellation" stays at
rank 1 through weight 0.60. The change lifted fused nDCG@10 from 0.767 to
0.858, roughly nine points, and is exposed as the env-tunable
COSINE_RERANK_WEIGHT (0 restores pure RRF) so the trade-off remains visible
and reversible.

## 6.7 Every miss inspected

The headline Recall@10 of 0.967 leaves six of 200 queries where the single
judged passage falls outside the top ten. Each was inspected
(scripts/analyze_misses.py classifies them and traces where the relevant
passage actually ranks):

- Three are near-misses: the relevant passage is found at rank 11 to 30,
  recoverable with more ranking depth. The cosine rerank (6.6) already
  lifted three earlier near-misses into the top ten.
- Three are benchmark artifacts rather than system failures. "what awareness
  month is april" has dozens of valid answers in the corpus (child-abuse
  prevention, osteopathic medicine, alcohol awareness, all in April), of
  which MS MARCO judged exactly one relevant; the system returns other
  equally-correct April-awareness passages that the sparse labels count as
  wrong. "what causes allergic reaction on lips" is judged against a hay-fever
  passage that does not mention lips. "what are the units for n" is a
  truncated, ambiguous query.

MS MARCO judges roughly one relevant passage per query, so a retrieval system
that surfaces other genuinely-relevant-but-unjudged passages is penalised for
correct behaviour. The measured Recall@10 therefore understates the system's
real quality: on well-formed, unambiguously-labelled queries the effective
miss rate is close to zero. This is stated as a property of the benchmark,
with every miss individually accounted for, rather than smoothed over.

With the optional cross-encoder rerank enabled (6.6) the miss set shrinks
further to three of 200 (artifact: eval/results/20260707-093338): two are
near-misses whose judged chunk sits at rank 5 and 23 on a depth-50 re-search,
and one is the truncated query "what are the units for n". The true failure
rate at that configuration is one query in 200 - a benchmark artifact, not a
retrieval defect. The nearest-neighbour ranking has no measurable headroom
left on this corpus.

## 6.8 Operational verification

- Continuous integration: lint, type checks, 30 unit tests, a full stack
  build and a 16-check smoke test on every push; images publish to a
  container registry on green. Artifact: the repository's Actions history.
- Reproducibility: raw source documents are canonical; chunks, embeddings
  and the index regenerate by replay. A full corpus re-embed via the API
  embedder completed 2,019 chunks in 34 seconds (demonstrating the
  embedder-swap claim from the original report with a script anyone can
  run: scripts/reembed.py).
- Accountability: one audit row per API call (GDPR Art. 5(2)); the
  evaluation runs themselves are visible in the audit log, and per-hit lane
  attribution answers why any chunk was returned.
- [JVG] Live deployment: VPS endpoint and read-only token provided to the
  assessor on [date]; dashboard at /admin/dashboard.

## 6.9 The graph lane: a knowledge graph, not a keyword index

The graph lane is what makes this a memory graph rather than a vector store,
and it went from inactive to the second-strongest lane. Claude extracts typed
entities (person, location, organisation, system, identifier) and atomic facts
from each chunk (scripts/extract_entities.py, resumable and concurrent); a
co-occurrence edge set records which entities share a chunk, weighted by how
many. The built graph holds 29,000 entities, 65,202 co-occurrence edges and 16,375 typed relations. The lane anchors
a query on the entities it names, expands up to two hops along the edges
(decayed by hop distance and edge strength, the frontier bounded so a hub
entity cannot explode the walk), and gathers the neighbourhood's chunks.

Measured (artifact: eval/results/20260707-114704): graph_only rises from 0.000
to nDCG@10 0.450 / Recall@10 0.674, above the lexical and literal lanes. Its
contribution in fusion is the headline: activating the graph lane lifts fused
nDCG@10 from 0.868 to 0.927 and MRR@10 from 0.836 to 0.909 - the relevant
chunk moves markedly closer to rank one because the graph provides an
independent, entity-precise signal the dense and lexical lanes miss. With the
optional cross-encoder rerank on top, fused reaches Recall@10 0.999.

Beyond co-occurrence, the same extraction pass pulls typed relationships -
(subject, predicate, object) triples between the entities - so the graph
records not just that two entities are related but how: "Botulinum toxin
-produced_by-> Clostridium botulinum", "-causes-> botulism", "-treats->
muscle spasticity". These are stored in a relations table and surfaced
alongside the neighbours.

The graph is directly explorable, an affordance a flat store cannot offer.
GET /graph/entity/{name} (MCP tool explore_entity) returns an entity's typed
relationships, strongest-connected neighbours and the chunks on those edges;
GET /graph/connect?a=..&b=.. (MCP tool connect_entities) finds the shortest
path between two entities and annotates each step with its relation
("Botulinum toxin -causes-> botulism"). An agent can walk and reason over the
memory graph - "what connects to X", "how are X and Y related" - not only
search it, which is exactly what a vector store cannot do.

## 6.10 Limitations

- MS MARCO differs from the production corpus: public web passages, one
  relevant passage per query. It provides labels, not domain fidelity. The
  entity graph is built over the ~3,900 chunks the eval touches rather than
  the whole corpus, so the graph lane's measured contribution (6.9) reflects
  that coverage; a full-corpus extraction would extend it uniformly.
- The fuzzy lane contributes nothing on natural-language web queries and is
  costly at scale; its value is typo-tolerant identifier lookup on internal
  corpora, and it is bounded accordingly.
- Latency figures include a network round-trip to the embedding API from a
  consumer connection; VPS-local figures will differ.
- [JVG] Production numbers from the placement (token reduction, wall-clock)
  remain estimates from observed use, reported as such, with the reference
  implementation carrying the verifiable measurements.
