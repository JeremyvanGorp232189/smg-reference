-- Per-search quality log: which queries run, how many hits they get and how
-- strong the top hit is. The audit_log records that /search was called; this
-- records what was asked and whether the corpus could answer - the diagnosis
-- table for "the system often misses".

CREATE TABLE search_log (
    id         BIGSERIAL PRIMARY KEY,
    caller     TEXT NOT NULL,
    query      TEXT NOT NULL,
    lanes      TEXT NOT NULL,
    n_hits     INT NOT NULL,
    top_score  REAL,
    -- calibrated relevance of the best hit (0-1); unlike top_score (the
    -- RRF+rerank blend) it cleanly separates real answers from noise, so the
    -- miss diagnostic filters on it. app.db adds it via ALTER for older volumes.
    top_cosine REAL,
    took_ms    INT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX search_log_created_at ON search_log (created_at);
