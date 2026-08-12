# Demonstration run (keyless configuration)

Corpus: 2,018 MS MARCO passages (all judged passages for the first 50 dev
queries + deterministic distractors). VOYAGE_API_KEY unset, so the vector and
graph lanes are inactive; retrieval runs on lexical + fuzzy + literal only.

Purpose: proves the eval harness end to end. The headline result already
holds without embeddings: RRF fusion (Recall@10 0.82, nDCG@10 0.64)
outperforms every individual lane (best single lane: literal, 0.63/0.41).

The full run (200k passages, 500 queries, vector lane active) replaces this
as baseline once API keys are configured.
