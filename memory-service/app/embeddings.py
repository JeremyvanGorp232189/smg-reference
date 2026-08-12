"""Voyage AI embedding client with a hard token-budget guard.

The guard exists because a runaway re-embed of a large corpus is real money:
ingest aborts mid-run before the configured budget is exceeded.
"""

import asyncio

import voyageai

from app.config import settings

_BATCH_SIZE = 128
_client: voyageai.AsyncClient | None = None


class TokenBudgetExceeded(RuntimeError):
    pass


class _Budget:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.spent = 0

    def charge(self, tokens: int) -> None:
        self.spent += tokens
        if self.spent > self.limit:
            raise TokenBudgetExceeded(
                f"embedding token budget exceeded: {self.spent} > {self.limit}"
            )


budget = _Budget(settings().voyage_max_tokens_per_run)


def _get_client() -> voyageai.AsyncClient:
    global _client
    if _client is None:
        _client = voyageai.AsyncClient(api_key=settings().voyage_api_key)
    return _client


def estimate_tokens(texts: list[str]) -> int:
    # Conservative heuristic: ~4 characters per token.
    return sum(len(t) for t in texts) // 4


def embeddings_enabled() -> bool:
    """Without a Voyage key the service still works: chunks are stored with a
    NULL embedding, the vector lane returns nothing, and the four other lanes
    carry the query. This keeps CI and keyless local runs fully testable."""
    return bool(settings().voyage_api_key)


async def embed_documents(texts: list[str]) -> list[list[float] | None]:
    if not embeddings_enabled():
        return [None] * len(texts)
    budget.charge(estimate_tokens(texts))
    client = _get_client()
    out: list[list[float] | None] = []
    for i in range(0, len(texts), _BATCH_SIZE):
        batch = texts[i : i + _BATCH_SIZE]
        result = await client.embed(
            batch,
            model=settings().voyage_model,
            input_type="document",
            output_dimension=settings().embed_dim,
        )
        out.extend([float(x) for x in embedding] for embedding in result.embeddings)
        if i + _BATCH_SIZE < len(texts):
            await asyncio.sleep(0.1)  # stay under rate limits on large ingests
    return out


_QUERY_CACHE: dict[tuple[str, int, str], list[float]] = {}
_QUERY_CACHE_MAX = 1024


async def embed_query(text: str) -> list[float]:
    """Query embeddings are cached (model, dim, text): repeated queries -
    eval ablations, dashboard reloads, agents retrying - skip the Voyage
    round-trip entirely."""
    key = (settings().voyage_model, settings().embed_dim, text)
    cached = _QUERY_CACHE.get(key)
    if cached is not None:
        return cached

    budget.charge(estimate_tokens([text]))
    client = _get_client()
    result = await client.embed(
        [text],
        model=settings().voyage_model,
        input_type="query",
        output_dimension=settings().embed_dim,
    )
    vector = [float(x) for x in result.embeddings[0]]
    if len(_QUERY_CACHE) >= _QUERY_CACHE_MAX:
        _QUERY_CACHE.pop(next(iter(_QUERY_CACHE)))  # drop oldest insertion
    _QUERY_CACHE[key] = vector
    return vector
