# Embedder throughput benchmark (generated 2026-07-06T07:32:02+00:00)

Identical 256 chunks from the live corpus (mean 334 chars);
full-corpus projection for 201818 chunks. Machine: local workstation;
Ollama on CPU, as in the original placement environment.
Regenerate: python scripts/benchmark_embedders.py

| backend | dim | sample wall-clock | chunks/s | projected full corpus |
|---|---|---|---|---|
| voyage-4 (cloud API) | 1024 | 3.1s | 81.8 | 41.1 min |
| bge-m3 (local Ollama, CPU) | 1024 | 210.8s | 1.2 | 46.2 h |
| nomic-embed-text (local Ollama, CPU) | 768 | 71.1s | 3.6 | 15.6 h |
