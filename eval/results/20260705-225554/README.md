# Demonstration run 2 (all lanes active, small corpus)

Same 2,018-passage subcorpus as the keyless run, now with voyage-4 embeddings
(2,019 chunks re-embedded in 34s via scripts/reembed.py). Direct comparison
against the keyless run (20260705-225044):

- fused Recall@10: 0.82 -> 1.00, nDCG@10: 0.64 -> 0.87
- vector_only saturates at 1.0 here because a 2k corpus is trivially easy
  for dense retrieval; the 200k-passage baseline run replaces this with
  realistic numbers.
- MMR diversification trades a little top-5 precision in fused (0.97 vs
  1.0 vector-only) for diversity - visible and explainable in per_query.csv.
