"""MCP endpoint (Model Context Protocol, Streamable HTTP transport, stateless).

Implements the JSON-RPC 2.0 lifecycle Claude Code / Claude Desktop / Cursor
speak: initialize -> notifications/initialized -> tools/list -> tools/call.
Stateless JSON responses are valid per the MCP spec (the server MAY answer
with application/json instead of an SSE stream). Bearer auth is shared with
the REST API.

Claude Code config:
    claude mcp add smg --transport http http://<host>:8080/mcp \
        --header "Authorization: Bearer <ROOT_TOKEN>"
"""

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

from app.auth import require_token
from app.db import get_pool
from app.retrieval import fusion
from app.retrieval.query_prep import sanitize_query

router = APIRouter()

PROTOCOL_VERSION = "2025-03-26"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_memory",
        "description": (
            "Search the knowledge base and return the most relevant chunks, "
            "best first. Each hit has a vector_cosine field (0-1) that is the "
            "semantic relevance of the chunk to the query: above ~0.6 is a "
            "strong match, ~0.4-0.6 is moderate, below ~0.35 is weak and often "
            "off-topic. Use it to judge whether the corpus actually answers the "
            "query rather than trusting rank alone. To get only confident "
            "matches (and possibly nothing, which is a valid honest answer), "
            "pass min_cosine, e.g. 0.4. Each hit also carries chunk_id and "
            "filename for provenance and follow-up with get_memory_item."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural-language or identifier query"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
                "min_cosine": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "default": 0.0,
                    "description": (
                        "drop hits whose semantic relevance is below this; "
                        "returns fewer or no results instead of weak ones"
                    ),
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_memory_item",
        "description": (
            "Fetch one chunk with full provenance (document, facts, entities) by chunk_id."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"chunk_id": {"type": "integer"}},
            "required": ["chunk_id"],
        },
    },
    {
        "name": "list_topics",
        "description": "List corpus topics with chunk counts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "explore_entity",
        "description": (
            "Walk the knowledge graph from a named entity: returns the entity, "
            "its typed relationships (subject -predicate-> object, e.g. "
            "'Botulinum toxin -treats-> muscle spasticity'), its most strongly "
            "connected neighbours and representative chunks. Use this to reason "
            "about an entity - 'what is X, what does it connect to' - rather "
            "than keyword search."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Entity name to explore"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
            },
            "required": ["name"],
        },
    },
    {
        "name": "connect_entities",
        "description": (
            "Find how two entities relate: the shortest path between them in the "
            "knowledge graph, annotated with the relationship at each step. "
            "Answers 'how are X and Y connected' with a chain a keyword search "
            "cannot produce."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "string", "description": "First entity name"},
                "b": {"type": "string", "description": "Second entity name"},
                "max_hops": {"type": "integer", "minimum": 1, "maximum": 5, "default": 3},
            },
            "required": ["a", "b"],
        },
    },
]


async def _tool_search_memory(arguments: dict[str, Any]) -> Any:
    # validate before acquiring the pool: MCP bypasses the SearchRequest model,
    # so a blank or multi-thousand-term query would otherwise reach the lanes
    query = sanitize_query(str(arguments["query"]))
    # MCP bypasses SearchRequest, so clamp the numeric args to the same bounds
    # (top_k 1..50, min_cosine 0..1): a negative top_k would otherwise reach a
    # SQL LIMIT and a huge one would do unbounded work
    top_k = max(1, min(50, int(arguments.get("top_k", 15))))
    min_cosine = max(0.0, min(1.0, float(arguments.get("min_cosine", 0.0))))
    pool = await get_pool()
    hits = await fusion.search(pool, query, top_k=top_k, min_cosine=min_cosine)
    hydrated = await fusion.hydrate(pool, hits)
    # an empty result under a relevance floor is a real, useful answer for an
    # agent ("nothing in the corpus is relevant"); make it explicit rather
    # than returning a bare [] the model might read as a tool failure
    if not hydrated and min_cosine > 0.0:
        return {
            "hits": [],
            "note": (
                "no chunk met the min_cosine relevance floor; the corpus likely "
                "does not contain a confident answer to this query"
            ),
        }
    return hydrated


def _require_int(arguments: dict[str, Any], key: str) -> int:
    """Validate a required integer argument with an agent-readable message
    instead of leaking a raw Python KeyError/ValueError through the tool."""
    if key not in arguments:
        raise ValueError(f"missing required argument: {key}")
    try:
        return int(arguments[key])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be an integer") from exc


async def _tool_get_memory_item(arguments: dict[str, Any]) -> Any:
    chunk_id = _require_int(arguments, "chunk_id")
    pool = await get_pool()
    row = await pool.fetchrow(
        """
        SELECT c.id, c.content, c.topic, d.filename, d.external_id, d.created_at
        FROM chunks c JOIN source_documents d ON d.id = c.document_id
        WHERE c.id = $1
        """,
        chunk_id,
    )
    if row is None:
        return {"error": f"chunk {chunk_id} not found"}
    facts = await pool.fetch("SELECT content FROM facts WHERE chunk_id = $1", chunk_id)
    entities = await pool.fetch(
        """
        SELECT e.name, e.kind FROM entities e
        JOIN chunk_entities ce ON ce.entity_id = e.id WHERE ce.chunk_id = $1
        """,
        chunk_id,
    )
    return {
        **{k: str(v) if k == "created_at" else v for k, v in dict(row).items()},
        "facts": [f["content"] for f in facts],
        "entities": [dict(e) for e in entities],
    }


async def _tool_list_topics(arguments: dict[str, Any]) -> Any:
    pool = await get_pool()
    rows = await pool.fetch(
        "SELECT topic, count(*) AS chunks FROM chunks GROUP BY topic ORDER BY chunks DESC"
    )
    return [dict(r) for r in rows]


async def _tool_explore_entity(arguments: dict[str, Any]) -> Any:
    from app import graph

    name = str(arguments.get("name", "")).strip()
    if not name:
        raise ValueError("missing required argument: name")
    limit = max(1, min(int(arguments.get("limit", 15)), 50))
    return await graph.explore_entity(await get_pool(), name, limit)


async def _tool_connect_entities(arguments: dict[str, Any]) -> Any:
    from app import graph

    a = str(arguments.get("a", "")).strip()
    b = str(arguments.get("b", "")).strip()
    if not a or not b:
        raise ValueError("both 'a' and 'b' entity names are required")
    max_hops = max(1, min(int(arguments.get("max_hops", 3)), 5))
    return await graph.connect_entities(await get_pool(), a, b, max_hops)


TOOL_HANDLERS = {
    "search_memory": _tool_search_memory,
    "get_memory_item": _tool_get_memory_item,
    "list_topics": _tool_list_topics,
    "explore_entity": _tool_explore_entity,
    "connect_entities": _tool_connect_entities,
}


def _result(request_id: Any, result: dict[str, Any]) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": request_id, "result": result})


def _error(request_id: Any, code: int, message: str) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
    )


async def dispatch(payload: dict[str, Any]) -> Response:
    method = payload.get("method", "")
    request_id = payload.get("id")
    params = payload.get("params") or {}

    # notifications carry no id and expect 202 with no body
    if request_id is None:
        return Response(status_code=202)

    if method == "initialize":
        return _result(
            request_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "smg-reference", "version": "0.1.0"},
            },
        )
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name", "")
        handler = TOOL_HANDLERS.get(name)
        if handler is None:
            return _error(request_id, -32602, f"unknown tool: {name}")
        try:
            data = await handler(params.get("arguments") or {})
        except Exception as exc:  # noqa: BLE001 - surface tool errors per MCP spec
            return _result(
                request_id,
                {"content": [{"type": "text", "text": f"tool error: {exc}"}], "isError": True},
            )
        return _result(
            request_id,
            {"content": [{"type": "text", "text": json.dumps(data, default=str)}]},
        )
    return _error(request_id, -32601, f"method not found: {method}")


@router.post("/mcp")
async def mcp_endpoint(request: Request, _: str = Depends(require_token)) -> Response:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        return _error(None, -32700, "parse error")
    if isinstance(payload, list):  # batch requests: not supported in stateless mode
        return _error(None, -32600, "batch requests not supported")
    return await dispatch(payload)


@router.get("/mcp")
async def mcp_get(_: str = Depends(require_token)) -> Response:
    # Stateless server: no server-initiated SSE stream to resume.
    return Response(status_code=405)
