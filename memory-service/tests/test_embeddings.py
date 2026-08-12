"""Query-embedding cache and budget guard, without network."""

from unittest.mock import AsyncMock, patch

import pytest

from app import embeddings


@pytest.fixture(autouse=True)
def clear_cache():
    embeddings._QUERY_CACHE.clear()
    yield
    embeddings._QUERY_CACHE.clear()


@pytest.mark.asyncio
async def test_embed_query_caches_repeat_calls(monkeypatch):
    monkeypatch.setattr(embeddings.settings(), "voyage_api_key", "test-key")
    fake_client = AsyncMock()
    fake_client.embed.return_value.embeddings = [[0.1, 0.2]]
    with patch.object(embeddings, "_get_client", return_value=fake_client):
        first = await embeddings.embed_query("same query")
        second = await embeddings.embed_query("same query")
    assert first == second == [0.1, 0.2]
    assert fake_client.embed.await_count == 1  # second call served from cache


@pytest.mark.asyncio
async def test_cache_evicts_oldest(monkeypatch):
    monkeypatch.setattr(embeddings.settings(), "voyage_api_key", "test-key")
    monkeypatch.setattr(embeddings, "_QUERY_CACHE_MAX", 2)
    fake_client = AsyncMock()
    fake_client.embed.return_value.embeddings = [[1.0]]
    with patch.object(embeddings, "_get_client", return_value=fake_client):
        await embeddings.embed_query("a")
        await embeddings.embed_query("b")
        await embeddings.embed_query("c")  # evicts "a"
        await embeddings.embed_query("a")  # miss again
    assert fake_client.embed.await_count == 4
    assert len(embeddings._QUERY_CACHE) == 2


def test_budget_guard_raises_past_limit():
    guard = embeddings._Budget(limit=10)
    guard.charge(8)
    with pytest.raises(embeddings.TokenBudgetExceeded):
        guard.charge(5)


@pytest.mark.asyncio
async def test_documents_skip_embedding_without_key(monkeypatch):
    monkeypatch.setattr(embeddings.settings(), "voyage_api_key", "")
    result = await embeddings.embed_documents(["x", "y"])
    assert result == [None, None]
