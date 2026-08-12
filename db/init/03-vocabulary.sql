-- Corpus vocabulary for the fuzzy lane: typo correction happens against
-- SHORT distinct lexemes (fast trigram matching), never against full chunk
-- content (15k+ candidate rechecks over 1500-char texts = seconds per term
-- at 200k scale). Populated after bulk ingest via /admin/vocabulary/rebuild.

CREATE TABLE vocabulary (
    word  TEXT PRIMARY KEY,   -- stemmed lexeme, as produced by to_tsvector
    ndoc  INT NOT NULL        -- document frequency (rarity signal)
);

CREATE INDEX vocabulary_word_trgm ON vocabulary USING gin (word gin_trgm_ops);
