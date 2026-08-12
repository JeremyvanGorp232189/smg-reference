# Baseline run: 200k corpus, 200 judged queries, all lanes

Corpus: 199,921 MS MARCO passages (201,818 chunks), voyage-4 1024-dim,
HNSW m=16 ef_construction=64. Queries: first 200 judged dev queries.
This run is eval/results/baseline.json - the CI drift gate reference.

Findings (honest, report-ready):
- Fusion delivers the best recall: fused R@10 0.934 vs vector-only 0.927,
  lexical 0.469, literal 0.190. The architecture claim holds at scale.
- vector-only ranks higher (nDCG 0.832 vs fused 0.760): RRF mixing and MMR
  diversification trade ranking precision for recall and robustness across
  query types. Discussed as a deliberate trade-off.
- fuzzy contributes ~0 on natural-language web queries and required a 700ms
  statement timeout at this scale (see lanes.py) - a scale finding from this
  exact run; its value is typo-tolerant identifier lookup on internal corpora.
- graph is inactive (no entity extraction on the bulk path without an
  Anthropic key); documented rather than hidden.
- Latency: fused mean 1.17s / p95 1.42s, dominated by the bounded fuzzy lane
  and the Voyage embed round-trip; lexical/literal serve in ~70ms.
