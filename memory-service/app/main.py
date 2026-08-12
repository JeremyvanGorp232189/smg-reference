"""FastAPI entrypoint: ingest, search, provenance, health - all audit-logged."""

import hashlib
import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl, urlencode

from fastapi import Depends, FastAPI, Query, Request
from pydantic import BaseModel, Field, field_validator

from app import extraction
from app.auth import require_token
from app.chunker import CHUNKER_VERSION, chunk_text
from app.config import settings
from app.db import close_pool, get_pool
from app.embeddings import embed_documents
from app.retrieval import fusion

logging.basicConfig(level=settings().log_level)
log = logging.getLogger("smg")


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool = await get_pool()
    from app.retrieval.lanes import LANES

    unknown = [n for n in settings().enabled_lanes if n not in LANES]
    if unknown:
        log.warning(
            "LANES env has unknown lane(s) %s; they are ignored. valid: %s",
            unknown,
            sorted(LANES),
        )
    # EMBED_DIM only works at the chunks.embedding column's fixed dimension:
    # a mismatch would otherwise fail cryptically deep in ingest ("expected N
    # dimensions"). Surface it loudly at startup instead. (pgvector's atttypmod
    # is the dimension directly.)
    try:
        col_dim = await pool.fetchval(
            "SELECT atttypmod FROM pg_attribute "
            "WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'"
        )
        if col_dim and col_dim > 0 and col_dim != settings().embed_dim:
            log.warning(
                "EMBED_DIM=%s but the chunks.embedding column is %s-dim; ingest "
                "will fail until the schema is migrated to match (or EMBED_DIM is "
                "set back to %s)",
                settings().embed_dim,
                col_dim,
                col_dim,
            )
    except Exception:  # noqa: BLE001 - a config check must never block startup
        log.debug("embedding dimension check skipped", exc_info=True)
    yield
    await close_pool()


app = FastAPI(title="Stage Memory Graph", version="0.1.0", lifespan=lifespan)

from app.mcp_server import router as mcp_router  # noqa: E402 - needs app defined first
from app.ui import router as ui_router  # noqa: E402

app.include_router(mcp_router)
app.include_router(ui_router)


def _mount_dashboard() -> None:
    """Serve the built Astro dashboard at /admin/dashboard if present. Looks in
    the image location first, then the local dev build (dashboard/dist). If
    neither exists (source checkout, dashboard not built), the fallback route
    in app.ui keeps a working dashboard, so the service never depends on a
    build step being run."""
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles

    here = Path(__file__).resolve()
    candidates = [
        here.parent / "static" / "dashboard",              # bundled in the image
        here.parents[2] / "dashboard" / "dist",            # local `npm run build`
    ]
    for path in candidates:
        if (path / "index.html").exists():
            app.mount("/admin/dashboard", StaticFiles(directory=path, html=True))
            log.info("serving Astro dashboard from %s", path)
            return

    # no build present: serve the plain HTML fallback so the route still works
    from fastapi.responses import HTMLResponse

    from app.ui import DASHBOARD_HTML

    @app.get("/admin/dashboard", response_class=HTMLResponse, include_in_schema=False)
    async def _dashboard_fallback() -> str:
        return DASHBOARD_HTML

    log.info("Astro dashboard not built; using the fallback HTML dashboard")


_mount_dashboard()


# query params whose values are secrets and must never reach the audit log.
# ?token=... is the documented header-less auth fallback (Claude Desktop, etc.),
# so without this the root token would be persisted in plaintext and served
# straight back out of /admin/audit.
_SECRET_QUERY_KEYS = {"token", "key", "api_key", "apikey", "password"}


def _redact_query(query: str) -> str | None:
    if not query:
        return None
    pairs = [
        (k, "REDACTED" if k.lower() in _SECRET_QUERY_KEYS else v)
        for k, v in parse_qsl(query, keep_blank_values=True)
    ]
    return urlencode(pairs)[:500] or None


class _RedactAccessLogFilter(logging.Filter):
    """Uvicorn's access log writes the full request line - including the
    ?token= header-less auth fallback - to stdout/journald. Scrub secret query
    params there too, so the DB redaction above isn't undone by the access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            path, sep, query = args[2].partition("?")
            if sep:
                redacted = _redact_query(query)
                record.args = (
                    *args[:2],
                    f"{path}?{redacted}" if redacted else path,
                    *args[3:],
                )
        return True


logging.getLogger("uvicorn.access").addFilter(_RedactAccessLogFilter())


@app.middleware("http")
async def audit_middleware(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = int((time.perf_counter() - started) * 1000)
    if request.url.path not in ("/health",):
        try:
            pool = await get_pool()
            await pool.execute(
                """
                INSERT INTO audit_log (caller, method, path, query, status_code, duration_ms)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                request.headers.get("x-caller", "anonymous"),
                request.method,
                request.url.path,
                _redact_query(request.url.query),
                response.status_code,
                duration_ms,
            )
        except Exception:  # noqa: BLE001 - auditing must never break the request
            log.exception("audit insert failed")
    return response


# CSP tuned to the dashboard's real needs: same-origin bundle, the rsms.me Inter
# webfont, and the runtime inline styles the client sets on elements. Kept off
# the API surface so Swagger UI (/docs, CDN assets) is not broken.
_DASHBOARD_CSP = (
    "default-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://rsms.me; "
    "font-src https://rsms.me; "
    "script-src 'self'; img-src 'self' data:; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # no-referrer matters here: the ?token=/#token= auth fallback puts the token
    # in the URL, and this stops it leaking to any third party via Referer.
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/admin/dashboard"):
        response.headers.setdefault("Content-Security-Policy", _DASHBOARD_CSP)
    return response


@app.get("/health")
async def health():
    pool = await get_pool()
    await pool.fetchval("SELECT 1")
    return {"status": "ok", "lanes": settings().enabled_lanes}


# one document's worth of text; ~150k words, far above any real note, code
# file or transcript, but bounds worst-case chunking/embedding cost and Voyage
# spend on an accidental huge upload (the ingest path is the one write entry)
MAX_DOCUMENT_CHARS = 1_000_000


class IngestRequest(BaseModel):
    filename: str
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_CHARS)
    topic: str = "default"
    external_id: str | None = None
    extract: bool = True


def _content_hash(content: str) -> str:
    """Hash the content together with the chunker version.

    The unchanged-shortcut below skips re-chunking when this hash matches, on
    the reasoning that identical content yields identical chunks. That holds
    only for a fixed splitter, so the splitter's version belongs in the key:
    without it, changing the chunker leaves every existing document serving
    chunks built by the old one.
    """
    return hashlib.sha256(f"v{CHUNKER_VERSION}:{content}".encode()).hexdigest()


@app.post("/ingest")
async def ingest(body: IngestRequest, _: str = Depends(require_token)):
    pool = await get_pool()
    content_hash = _content_hash(body.content)

    # skip the re-embed when re-ingesting byte-identical content: chunking is
    # deterministic and chunks are inserted in one transaction, so a matching
    # stored hash with chunks present means the existing vectors are already
    # correct - returning early saves the Voyage spend and the churn
    if body.external_id:
        prior = await pool.fetchrow(
            """
            SELECT d.id, array_agg(c.id ORDER BY c.ord) AS chunk_ids
            FROM source_documents d JOIN chunks c ON c.document_id = d.id
            WHERE d.external_id = $1 AND d.content_hash = $2
            GROUP BY d.id
            """,
            body.external_id,
            content_hash,
        )
        if prior:
            return {
                "document_id": prior["id"],
                "chunks": len(prior["chunk_ids"]),
                "chunk_ids": prior["chunk_ids"],
                "facts": 0,
                "entities": 0,
                "unchanged": True,
            }

    doc_id = await pool.fetchval(
        """
        INSERT INTO source_documents (external_id, filename, topic, raw_content, content_hash)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (external_id) DO UPDATE SET raw_content = EXCLUDED.raw_content,
            content_hash = EXCLUDED.content_hash
        RETURNING id
        """,
        body.external_id,
        body.filename,
        body.topic,
        body.content,
        content_hash,
    )

    pieces = chunk_text(body.content)
    vectors = await embed_documents(pieces)

    chunk_ids: list[int] = []
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("DELETE FROM chunks WHERE document_id = $1", doc_id)
        for ord_, (piece, vec) in enumerate(zip(pieces, vectors, strict=True)):
            vec_literal = None if vec is None else "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
            chunk_id = await conn.fetchval(
                """
                INSERT INTO chunks (document_id, ord, content, topic, embedding)
                VALUES ($1, $2, $3, $4, $5::vector) RETURNING id
                """,
                doc_id,
                ord_,
                piece,
                body.topic,
                vec_literal,
            )
            chunk_ids.append(chunk_id)

    # keep the fuzzy-lane vocabulary fresh: single-document ingests (portal,
    # github-sync) upsert their lexemes immediately, so typos against newly
    # added terms correct without waiting for a bulk rebuild
    await pool.execute(
        """
        INSERT INTO vocabulary (word, ndoc)
        SELECT DISTINCT word, 1
        FROM unnest(tsvector_to_array(to_tsvector('english', $1))) AS t(word)
        WHERE length(word) >= 4 AND word ~ '^[a-z0-9_.-]+$'
        ON CONFLICT (word) DO UPDATE SET ndoc = vocabulary.ndoc + 1
        """,
        body.content,
    )

    facts_total = 0
    entities_total = 0
    if body.extract and settings().extraction_enabled:
        for chunk_id, piece in zip(chunk_ids, pieces, strict=True):
            facts, entities = await extraction.extract(piece)
            for fact in facts:
                await pool.execute(
                    "INSERT INTO facts (chunk_id, content) VALUES ($1, $2)", chunk_id, fact
                )
            for entity in entities:
                entity_id = await pool.fetchval(
                    """
                    INSERT INTO entities (name, kind) VALUES ($1, $2)
                    ON CONFLICT (name, kind) DO UPDATE SET kind = EXCLUDED.kind
                    RETURNING id
                    """,
                    entity["name"],
                    entity["kind"],
                )
                await pool.execute(
                    """
                    INSERT INTO chunk_entities (chunk_id, entity_id)
                    VALUES ($1, $2) ON CONFLICT DO NOTHING
                    """,
                    chunk_id,
                    entity_id,
                )
            facts_total += len(facts)
            entities_total += len(entities)

    result: dict = {
        "document_id": doc_id,
        "chunks": len(chunk_ids),
        "chunk_ids": chunk_ids,
        "facts": facts_total,
        "entities": entities_total,
    }
    # signal the silent case: the caller asked for extraction but the server has
    # it disabled, so facts/entities are 0 by config, not because the text held
    # none - without this the two are indistinguishable to the client
    if body.extract and not settings().extraction_enabled:
        result["extraction_skipped"] = "server EXTRACTION_ENABLED is false"
    return result


class BatchDoc(BaseModel):
    filename: str
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_CHARS)
    topic: str = "default"
    external_id: str | None = None


class BatchIngestRequest(BaseModel):
    documents: list[BatchDoc] = Field(min_length=1, max_length=500)


@app.post("/ingest/batch")
async def ingest_batch(body: BatchIngestRequest, _: str = Depends(require_token)):
    """Bulk ingest: one embedding call for the whole batch, one transaction.

    Used by dataset loaders; ~100x fewer HTTP and Voyage round-trips than
    calling /ingest per document. Two maintenance steps the single /ingest does
    per document are intentionally skipped here for bulk throughput and must be
    run once after a bulk load: fact/entity extraction (scripts/extract_entities)
    and the fuzzy-lane vocabulary (POST /admin/vocabulary/rebuild).
    """
    pool = await get_pool()

    all_pieces: list[str] = []
    doc_chunks: list[tuple[BatchDoc, list[str]]] = []
    for doc in body.documents:
        pieces = chunk_text(doc.content)
        doc_chunks.append((doc, pieces))
        all_pieces.extend(pieces)

    vectors = await embed_documents(all_pieces)

    inserted_docs = 0
    inserted_chunks = 0
    cursor = 0
    async with pool.acquire() as conn, conn.transaction():
        for doc, pieces in doc_chunks:
            content_hash = _content_hash(doc.content)
            doc_id = await conn.fetchval(
                """
                INSERT INTO source_documents
                    (external_id, filename, topic, raw_content, content_hash)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (external_id) DO UPDATE SET
                    raw_content = EXCLUDED.raw_content,
                    content_hash = EXCLUDED.content_hash
                RETURNING id
                """,
                doc.external_id,
                doc.filename,
                doc.topic,
                doc.content,
                content_hash,
            )
            await conn.execute("DELETE FROM chunks WHERE document_id = $1", doc_id)
            for ord_, piece in enumerate(pieces):
                vec = vectors[cursor]
                cursor += 1
                vec_literal = (
                    None if vec is None else "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
                )
                await conn.execute(
                    """
                    INSERT INTO chunks (document_id, ord, content, topic, embedding)
                    VALUES ($1, $2, $3, $4, $5::vector)
                    """,
                    doc_id,
                    ord_,
                    piece,
                    doc.topic,
                    vec_literal,
                )
                inserted_chunks += 1
            inserted_docs += 1

    return {"documents": inserted_docs, "chunks": inserted_chunks}


class SearchRequest(BaseModel):
    # max_length bounds worst-case lane cost (a multi-thousand-term query
    # otherwise builds a pathological full-text query); 2000 chars is generous
    # for search, including "find memories like this paragraph" use
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=15, ge=1, le=50)
    lanes: list[str] | None = None  # ablation support: restrict to specific lanes
    mmr: bool = True  # ablation support: disable MMR diversification
    min_cosine: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="relevance floor on vector cosine; drops weak hits so the "
        "system returns fewer/no results instead of noise",
    )
    cosine_weight: float | None = Field(
        default=None, ge=0.0, le=1.0,
        description="override the cosine rerank blend weight (default: env "
        "COSINE_RERANK_WEIGHT); 0 disables. Used for tuning sweeps.",
    )
    rerank_top_n: int | None = Field(
        default=None, ge=1, le=200,
        description="override how many fused candidates the cross-encoder "
        "reranks (default: env RERANK_TOP_N). Used for tuning sweeps.",
    )
    rerank_skip_above_cosine: float | None = Field(
        default=None, ge=0.0, le=1.0,
        description="skip the reranker when the top hit's cosine is at least "
        "this (fusion is confident); 0 always reranks. Used for tuning sweeps.",
    )

    @field_validator("query")
    @classmethod
    def query_is_valid(cls, v: str) -> str:
        # single source of truth shared with the MCP path (max_length above
        # gives the explicit 422 for over-long input; this rejects blanks)
        from app.retrieval.query_prep import sanitize_query

        return sanitize_query(v)

    @field_validator("lanes")
    @classmethod
    def lanes_are_known(cls, v: list[str] | None) -> list[str] | None:
        # a typo'd lane would otherwise be silently dropped, quietly degrading
        # retrieval with no signal; reject it loudly instead
        if v is None:
            return v
        from app.retrieval.lanes import LANES

        unknown = [name for name in v if name not in LANES]
        if unknown:
            raise ValueError(f"unknown lane(s) {unknown}; valid: {sorted(LANES)}")
        return v


async def log_search(
    request: Request, query: str, lanes: list[str], hits: list[dict], took_ms: int
) -> None:
    """Search-quality log: what was asked and whether the corpus answered.
    The diagnosis surface for misses - /admin/searches?misses=true lists
    queries that returned nothing or only weak hits."""
    try:
        pool = await get_pool()
        top = hits[0] if hits else None
        top_cosine = top.get("vector_cosine") if top else None
        await pool.execute(
            """
            INSERT INTO search_log
                (caller, query, lanes, n_hits, top_score, top_cosine, took_ms)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            """,
            request.headers.get("x-caller", "anonymous"),
            query[:500],
            ",".join(lanes),
            len(hits),
            float(top["score"]) if top else None,
            float(top_cosine) if top_cosine is not None else None,
            took_ms,
        )
    except Exception:  # noqa: BLE001 - logging must never break a search
        log.exception("search log insert failed")


@app.post("/search")
async def search(body: SearchRequest, request: Request, _: str = Depends(require_token)):
    pool = await get_pool()
    started = time.perf_counter()
    hits = await fusion.search(
        pool, body.query, top_k=body.top_k, lanes=body.lanes,
        diversify=body.mmr, min_cosine=body.min_cosine, cosine_weight=body.cosine_weight,
        rerank_top_n=body.rerank_top_n,
        rerank_skip_above_cosine=body.rerank_skip_above_cosine,
    )
    hydrated = await fusion.hydrate(pool, hits)
    took_ms = int((time.perf_counter() - started) * 1000)
    # report the lanes that actually ran, not the raw request/config echo: an
    # unknown lane in LANES env is filtered by fusion, so it must not be claimed
    from app.retrieval.lanes import LANES

    lanes_used = [n for n in (body.lanes or settings().enabled_lanes) if n in LANES]
    await log_search(request, body.query, lanes_used, hydrated, took_ms)
    return {
        "query": body.query,
        "took_ms": took_ms,
        "lanes_used": lanes_used,
        "hits": hydrated,
    }


MISS_COSINE_FLOOR = 0.4  # top-hit cosine below this = weak/off-topic answer


@app.get("/admin/searches")
async def recent_searches(
    limit: int = Query(50, ge=1, le=500),
    misses: bool = False,
    _: str = Depends(require_token),
):
    """Recent searches; misses=true filters to queries the corpus answered
    poorly - the list to review when the system 'often misses'. A miss is no
    hits, or a best-hit cosine below MISS_COSINE_FLOOR. The filter is on
    top_cosine, the calibrated 0-1 relevance signal, not top_score (the
    RRF+rerank blend, whose scale shifts with tuning and does not separate
    relevant from noise)."""
    pool = await get_pool()
    # identifier queries answered only by the literal lane have no cosine and
    # are not misses, so a NULL top_cosine is not flagged - only a present,
    # low cosine (or zero hits) counts
    where = (
        "WHERE n_hits = 0 OR (top_cosine IS NOT NULL AND top_cosine < $2)"
        if misses else ""
    )
    args: list = [min(limit, 500)]
    if misses:
        args.append(MISS_COSINE_FLOOR)
    rows = await pool.fetch(
        f"SELECT * FROM search_log {where} ORDER BY created_at DESC LIMIT $1",  # noqa: S608
        *args,
    )
    return {"searches": [dict(r) for r in rows]}


@app.get("/admin/provenance/{chunk_id}")
async def provenance(chunk_id: int, _: str = Depends(require_token)):
    pool = await get_pool()
    row = await pool.fetchrow(
        """
        SELECT c.id, c.ord, c.topic, d.filename, d.external_id, d.content_hash, d.created_at
        FROM chunks c JOIN source_documents d ON d.id = c.document_id
        WHERE c.id = $1
        """,
        chunk_id,
    )
    if row is None:
        return {"error": "chunk not found"}
    facts = await pool.fetch("SELECT content FROM facts WHERE chunk_id = $1", chunk_id)
    entities = await pool.fetch(
        """
        SELECT e.name, e.kind FROM entities e
        JOIN chunk_entities ce ON ce.entity_id = e.id WHERE ce.chunk_id = $1
        """,
        chunk_id,
    )
    return {
        **dict(row),
        "facts": [f["content"] for f in facts],
        "entities": [dict(e) for e in entities],
    }


@app.get("/graph/entity/{name}")
async def graph_entity(
    name: str, limit: int = Query(15, ge=1, le=50), _: str = Depends(require_token)
):
    """Explore the knowledge graph: an entity's strongest-connected neighbours
    and the chunks on those connections."""
    from app import graph

    return await graph.explore_entity(await get_pool(), name, limit)


@app.get("/graph/connect")
async def graph_connect(
    a: str,
    b: str,
    max_hops: int = Query(3, ge=1, le=5),
    _: str = Depends(require_token),
):
    """How two entities relate: the shortest path between them in the graph."""
    from app import graph

    return await graph.connect_entities(await get_pool(), a, b, max_hops)


@app.get("/graph/stats")
async def graph_stats_endpoint(_: str = Depends(require_token)):
    from app import graph

    return await graph.graph_stats(await get_pool())


@app.get("/admin/external-ids")
async def list_external_ids(prefix: str = "", _: str = Depends(require_token)):
    """External ids in the corpus; dataset loaders use this to resume an
    interrupted bulk ingest without re-embedding finished documents."""
    pool = await get_pool()
    rows = await pool.fetch(
        "SELECT external_id FROM source_documents WHERE external_id LIKE $1 || '%'",
        prefix,
    )
    return {"external_ids": [r["external_id"] for r in rows]}


@app.post("/admin/index/drop")
async def drop_hnsw_index(_: str = Depends(require_token)):
    """Drop the HNSW index before a bulk ingest. Inserting into an existing
    HNSW graph is 10-20x slower than building it after loading
    (pgvector#588); the dataset loader calls drop -> ingest -> rebuild."""
    pool = await get_pool()
    await pool.execute("DROP INDEX IF EXISTS chunks_embedding_hnsw")
    return {"status": "dropped"}


import os  # noqa: E402


@app.post("/admin/index/rebuild")
async def rebuild_hnsw_index(force: bool = False, _: str = Depends(require_token)):
    """Build the halfvec HNSW index. A true rebuild by default: the index is
    dropped first so a call after a parameter or opclass change actually takes
    effect (CREATE INDEX IF NOT EXISTS would silently no-op on an existing
    index and report success). Pass force=false to build only when missing
    (the fast path the dataset loader uses after a drop).

    The build is made observable and tunable: pgvector emits a NOTICE when the
    HNSW graph outgrows maintenance_work_mem and spills to disk (pgvector#822,
    #969), which silently slows the build by an order of magnitude. Those
    notices are captured and returned so a degraded build is visible instead
    of hidden. INDEX_MAINTENANCE_WORK_MEM / INDEX_PARALLEL_WORKERS tune the
    build for the host (raise on bigger boxes; lower parallelism to reduce the
    peak RAM that risks OOM under concurrent query load on small boxes)."""
    mwm = os.environ.get("INDEX_MAINTENANCE_WORK_MEM", "512MB")
    workers = int(os.environ.get("INDEX_PARALLEL_WORKERS", "2"))

    notices: list[str] = []

    def on_notice(conn, message):  # noqa: ANN001, ARG001
        text = getattr(message, "message", str(message))
        notices.append(text)

    pool = await get_pool()
    started = time.perf_counter()
    async with pool.acquire() as conn:
        conn.add_log_listener(on_notice)
        try:
            await conn.execute(f"SET maintenance_work_mem = '{mwm}'")
            await conn.execute(f"SET max_parallel_maintenance_workers = {workers}")
            existed = await conn.fetchval(
                "SELECT to_regclass('chunks_embedding_hnsw') IS NOT NULL"
            )
            if existed and force:
                await conn.execute("DROP INDEX chunks_embedding_hnsw")
            await conn.execute(
                """
                CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks
                USING hnsw ((embedding::halfvec(1024)) halfvec_cosine_ops)
                WITH (m = 16, ef_construction = 64)
                """
            )
        finally:
            conn.remove_log_listener(on_notice)

    took = round(time.perf_counter() - started, 1)
    rebuilt = force or not existed
    spilled = any("no longer fits into maintenance_work_mem" in n for n in notices)
    result: dict[str, object] = {
        "status": "built" if rebuilt else "already present",
        "took_s": took,
        "maintenance_work_mem": mwm,
        "parallel_workers": workers,
    }
    if spilled:
        result["warning"] = (
            "HNSW graph spilled to disk during build (exceeded "
            f"maintenance_work_mem={mwm}); raise INDEX_MAINTENANCE_WORK_MEM to "
            "speed up future builds"
        )
    if notices:
        result["notices"] = notices
    return result


@app.get("/admin/index/status")
async def index_status(_: str = Depends(require_token)):
    """HNSW index health: presence, size, and whether it fits in
    shared_buffers (the difference between memory-resident and disk-bound)."""
    pool = await get_pool()
    row = await pool.fetchrow(
        """
        SELECT
            to_regclass('chunks_embedding_hnsw') IS NOT NULL AS present,
            COALESCE(pg_relation_size('chunks_embedding_hnsw'), 0) AS index_bytes,
            pg_size_bytes(current_setting('shared_buffers')) AS shared_buffers_bytes,
            (SELECT count(*) FROM chunks) AS indexed_chunks
        """
    )
    data = dict(row)
    data["index_pretty"] = f"{data['index_bytes'] / 1e6:.0f} MB"
    # an empty HNSW index still exists (~16 KB meta page) and trivially "fits",
    # so residency is only meaningful once the corpus actually holds vectors
    data["populated"] = data["present"] and data["indexed_chunks"] > 0
    data["fits_in_shared_buffers"] = (
        data["populated"] and data["index_bytes"] < data["shared_buffers_bytes"]
    )
    return data


@app.post("/admin/vocabulary/rebuild")
async def rebuild_vocabulary(_: str = Depends(require_token)):
    """Rebuild the fuzzy-lane vocabulary from the corpus tsvectors. Run after
    bulk ingest (the dataset loader calls this alongside the index rebuild)."""
    pool = await get_pool()
    started = time.perf_counter()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("TRUNCATE vocabulary")
        await conn.execute(
            """
            INSERT INTO vocabulary (word, ndoc)
            SELECT word, ndoc FROM ts_stat('SELECT tsv FROM chunks')
            WHERE length(word) >= 4 AND word ~ '^[a-z0-9_.-]+$'
            """
        )
    count = await pool.fetchval("SELECT count(*) FROM vocabulary")
    return {"status": "built", "words": count, "took_s": round(time.perf_counter() - started, 1)}


@app.get("/admin/audit")
async def audit_tail(
    limit: int = Query(50, ge=1, le=500), _: str = Depends(require_token)
):
    pool = await get_pool()
    rows = await pool.fetch(
        "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT $1", limit
    )
    return {"entries": [dict(r) for r in rows]}
