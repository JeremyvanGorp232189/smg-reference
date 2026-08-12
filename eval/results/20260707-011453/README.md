# Confidence-interval demonstration run

Full 11-config run after adding the bootstrap CI to the harness. This is the
committed source for the 95% intervals cited in report section 6.2:
- fused Recall@10 0.962, 95% CI [0.934, 0.985]
- fused nDCG@10   0.860, 95% CI [0.821, 0.896]

NOT promoted to baseline.json: the point estimates vary ~0.01 run-to-run from
HNSW approximate search (fused Recall@5 0.944 here vs 0.934 in the committed
baseline), which is exactly the sampling/approximation uncertainty the CI
captures. The audited baseline (20260706-233928) remains the gate anchor;
chasing a fresh point estimate would be churn within the interval.
