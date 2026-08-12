# Denser-graph baseline

After the typed-relations backfill enriched the entity graph (11,563
entities, 26,091 co-occurrence edges, 3,023 typed relations), the graph lane's
coverage improved and lifted the fused result again.

Versus the previous graph-active baseline (20260707-114704):
- graph_only nDCG@10 0.400 -> 0.450, Recall@10 0.590 -> 0.674
- fused       nDCG@10 0.916 -> 0.927, MRR@10 0.898 -> 0.909, R@10 0.984
  (95% CI [0.898, 0.954]). With the optional cross-encoder rerank, higher still.
