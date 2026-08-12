"""MCP JSON-RPC dispatch, tested without a database."""

import json
from unittest.mock import patch

import pytest

import app.mcp_server as mcp_server
from app.mcp_server import TOOLS, dispatch


async def _fake_pool():
    return object()  # fake_search/fake_hydrate ignore the pool


@pytest.mark.asyncio
async def test_initialize_handshake():
    response = await dispatch({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    body = json.loads(response.body)
    assert body["result"]["protocolVersion"]
    assert body["result"]["serverInfo"]["name"] == "smg-reference"
    assert "tools" in body["result"]["capabilities"]


@pytest.mark.asyncio
async def test_initialized_notification_returns_202():
    response = await dispatch({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert response.status_code == 202


@pytest.mark.asyncio
async def test_tools_list_exposes_search():
    response = await dispatch({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    body = json.loads(response.body)
    names = {tool["name"] for tool in body["result"]["tools"]}
    assert {"search_memory", "get_memory_item", "list_topics"} <= names
    # every tool must carry a JSON schema for its input
    assert all("inputSchema" in tool for tool in TOOLS)


@pytest.mark.asyncio
async def test_search_memory_passes_min_cosine_and_guides_relevance():
    search_tool = next(t for t in TOOLS if t["name"] == "search_memory")
    # the agent must be able to request a relevance floor
    assert "min_cosine" in search_tool["inputSchema"]["properties"]
    # and be told what the cosine signal means, or it cannot use it
    assert "vector_cosine" in search_tool["description"]

    captured: dict = {}

    async def fake_search(pool, query, top_k=15, min_cosine=0.0, **kw):
        captured["min_cosine"] = min_cosine
        return []

    async def fake_hydrate(pool, hits):
        return []

    with (
        patch.object(mcp_server.fusion, "search", fake_search),
        patch.object(mcp_server.fusion, "hydrate", fake_hydrate),
        patch.object(mcp_server, "get_pool", _fake_pool),
    ):
        result = await mcp_server._tool_search_memory({"query": "x", "min_cosine": 0.4})

    assert captured["min_cosine"] == 0.4
    # an empty floored result is an explicit honest answer, not a bare []
    assert result["hits"] == []
    assert "note" in result


@pytest.mark.asyncio
async def test_search_memory_rejects_blank_query():
    # the MCP path bypasses the REST SearchRequest model, so it must apply the
    # shared query guard itself or a blank query reaches the lanes as noise
    response = await dispatch(
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {"name": "search_memory", "arguments": {"query": "   "}},
        }
    )
    body = json.loads(response.body)
    assert body["result"]["isError"] is True
    assert "blank" in body["result"]["content"][0]["text"]


@pytest.mark.asyncio
async def test_get_memory_item_clean_errors():
    # bad input must yield an agent-readable message, not a leaked Python
    # KeyError/ValueError from int() or dict access
    for args, expected in (
        ({}, "missing required argument: chunk_id"),
        ({"chunk_id": "abc"}, "chunk_id must be an integer"),
    ):
        response = await dispatch(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "get_memory_item", "arguments": args},
            }
        )
        body = json.loads(response.body)
        assert body["result"]["isError"] is True
        assert expected in body["result"]["content"][0]["text"]


@pytest.mark.asyncio
async def test_unknown_method_is_jsonrpc_error():
    response = await dispatch({"jsonrpc": "2.0", "id": 3, "method": "bogus/method"})
    body = json.loads(response.body)
    assert body["error"]["code"] == -32601


@pytest.mark.asyncio
async def test_unknown_tool_is_invalid_params():
    response = await dispatch(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nope"}}
    )
    body = json.loads(response.body)
    assert body["error"]["code"] == -32602


@pytest.mark.asyncio
async def test_tool_errors_surface_as_isError_result():
    # a failing tool is an isError tool result per MCP spec, not a protocol
    # error; forced deterministically so the test never depends on whether
    # a live database happens to be reachable
    async def broken(arguments):
        raise RuntimeError("tool down")

    with patch.dict(mcp_server.TOOL_HANDLERS, {"search_memory": broken}):
        response = await dispatch(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "search_memory", "arguments": {"query": "x"}},
            }
        )
    body = json.loads(response.body)
    assert body["result"]["isError"] is True
    assert "tool down" in body["result"]["content"][0]["text"]
