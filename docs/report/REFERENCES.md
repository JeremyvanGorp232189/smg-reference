# References (APA7, at the end of the document)

> These are the sources the implementation actually applies, drawn from the
> code and the report. Each is marked with where it is used so you can verify
> it against the source before submitting. [JVG: confirm every entry against
> the original; fix any detail I have approximated, especially page numbers,
> volume/issue, and exact titles.]

## Methods and algorithms the code applies

Cormack, G. V., Clarke, C. L. A., & Buettcher, S. (2009). Reciprocal rank
fusion outperforms Condorcet and individual rank learning methods. In
*Proceedings of the 32nd International ACM SIGIR Conference on Research and
Development in Information Retrieval* (pp. 758-759). ACM.
[Applied in: fusion.py, RRF with k=60.]

Manning, C. D., Raghavan, P., & Schütze, H. (2008). *Introduction to
information retrieval*. Cambridge University Press.
[Applied in: eval/metrics.py, Recall, MRR and nDCG definitions.]

Malkov, Y. A., & Yashunin, D. A. (2020). Efficient and robust approximate
nearest neighbor search using hierarchical navigable small world graphs.
*IEEE Transactions on Pattern Analysis and Machine Intelligence, 42*(4),
824-836. [Applied in: the HNSW vector index.]

## Corpus and benchmark

Nguyen, T., Rosenberg, M., Song, X., Gao, J., Tiwary, S., Majumder, R., &
Deng, L. (2016). MS MARCO: A human generated machine reading comprehension
dataset. *arXiv preprint arXiv:1611.09268*.
[The evaluation corpus and its relevance judgements.]

Thakur, N., Reimers, N., Rücklé, A., Srivastava, A., & Gurevych, I. (2021).
BEIR: A heterogeneous benchmark for zero-shot evaluation of information
retrieval models. *arXiv preprint arXiv:2104.08663*.
[Context for using judged passages as an IR benchmark.]

## Engineering sources the build relies on

pgvector. (2024). *pgvector: Open-source vector similarity search for
Postgres* [Computer software]. GitHub. https://github.com/pgvector/pgvector
[Issue #588 on building the HNSW index after bulk load; halfvec and iterative
scans; applied in the index build and the two-stage vector lane.]

Amazon Web Services. (2025). *Supercharging vector search performance and
relevance with pgvector 0.8.0 on Amazon Aurora PostgreSQL* [Blog post].
[Guidance applied in the halfvec memory-resident index and ef_search tuning.]

Voyage AI. (2024). *Voyage embeddings and rerank documentation* [Technical
documentation]. https://docs.voyageai.com
[The voyage-4 embedding model and the rerank-2.5 cross-encoder used in the
optional rerank stage.]

Anthropic. (2024). *Model Context Protocol specification* [Technical
specification]. https://modelcontextprotocol.io
[The MCP transport the memory service exposes for AI assistants.]

## Note on placement of references

In the first submission the reference list sat in the middle of the document,
which the assessment flagged under structure (C7). Here it belongs at the very
end, after the reflection, before any appendices.
