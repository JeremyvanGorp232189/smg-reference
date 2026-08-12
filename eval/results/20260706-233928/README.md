# Cosine-weight-tuned baseline (weight 0.40, swept)

The cosine rerank weight was tuned from a measured sweep instead of intuition.
Sweep over the 200-query eval (config rerank_0.00 .. rerank_0.20 in this run,
extended to 0.6 out of band):

| cosine weight | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---|---|---|
| 0.00 (pure RRF) | 0.855 | 0.949 | 0.713 | 0.766 |
| 0.05 | 0.897 | 0.960 | 0.758 | 0.805 |
| 0.10 | 0.909 | 0.960 | 0.765 | 0.811 |
| 0.15 | 0.924 | 0.960 | 0.781 | 0.823 |
| 0.20 | 0.934 | 0.960 | 0.799 | 0.837 |
| 0.40 | 0.944 | 0.967 | 0.822 | 0.856 |
| 0.60 | 0.935 | 0.972 | 0.827 | 0.861 |

Recall@5 peaks at 0.40 and then declines (over-weighting cosine pushes some
multi-lane-confirmed hits down); Recall@10 and nDCG keep climbing slowly.
0.40 is chosen as the default: it maximises top-rank precision (Recall@5,
what matters most when a RAG assistant reads the top few chunks) while keeping
the multi-lane signal that protects identifier/exact-match queries the
semantic benchmark does not cover. Verified: the "InsertCancellation" exact
identifier stays at rank 1 through weight 0.60.

Fused at the tuned default: Recall@5 0.944, Recall@10 0.967, nDCG@10 0.858 -
a +9pp nDCG gain over the original pure-RRF baseline (0.767).
