"""Cross-encoder rerank of the fused top candidates via Voyage rerank.

RRF and cosine order by vector proximity; a cross-encoder scores each
query-document pair directly, so it separates a chunk that truly answers the
query from one that is merely near it in embedding space - the fine ranking
detail cosine blurs. Applied only to the fused top-N (one API call), gated by
the Voyage key, and fails soft: any error leaves the fusion order untouched so
a reranker outage never breaks search.
"""

import logging

import voyageai

from app.config import settings

log = logging.getLogger("smg")

_client: voyageai.AsyncClient | None = None


def rerank_enabled() -> bool:
    return settings().rerank_enabled and bool(settings().voyage_api_key)


def _get_client() -> voyageai.AsyncClient:
    global _client
    if _client is None:
        _client = voyageai.AsyncClient(api_key=settings().voyage_api_key)
    return _client


async def rerank(query: str, candidates: list[tuple[int, str]]) -> list[int] | None:
    """Return chunk_ids reordered by cross-encoder relevance, best first, or
    None to signal "keep the existing order" (disabled, empty, or an error)."""
    if not rerank_enabled() or len(candidates) < 2:
        return None
    documents = [text for _, text in candidates]
    try:
        result = await _get_client().rerank(
            query, documents, model=settings().rerank_model, top_k=len(documents)
        )
    except Exception:  # noqa: BLE001 - a reranker outage must not break search
        log.exception("rerank failed; keeping fusion order")
        return None
    return [candidates[r.index][0] for r in result.results]
