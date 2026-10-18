-- 0002_kg.sql - knowledge-graph extraction: transcript chunks + per-chunk LLM results.
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS kg_chunks (
    id            INTEGER PRIMARY KEY,
    transcript_id INTEGER NOT NULL REFERENCES transcripts (id),
    media_id      INTEGER NOT NULL REFERENCES media (id),
    seq           INTEGER NOT NULL,
    start_sec     REAL,
    end_sec       REAL,
    n_words       INTEGER NOT NULL,
    text          TEXT NOT NULL,
    UNIQUE (transcript_id, seq)
);

CREATE TABLE IF NOT EXISTS kg_extractions (
    id            INTEGER PRIMARY KEY,
    chunk_id      INTEGER NOT NULL REFERENCES kg_chunks (id),
    provider      TEXT NOT NULL,            -- 'openai' | 'kimi'
    model         TEXT,
    status        TEXT NOT NULL CHECK (status IN ('claimed', 'ok', 'failed')),
    claimed_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    finished_at   TEXT,
    latency_sec   REAL,
    input_tokens  INTEGER,
    output_tokens INTEGER,
    cost_usd      REAL,                     -- NULL when not metered (subscription CLI)
    rel_dropped   INTEGER DEFAULT 0,        -- relationships dropped for dangling entity ids
    error         TEXT,
    result_json   TEXT,
    UNIQUE (chunk_id, provider)
);

CREATE INDEX IF NOT EXISTS idx_kg_chunks_media ON kg_chunks (media_id);
CREATE INDEX IF NOT EXISTS idx_kg_ext_status ON kg_extractions (status);

INSERT OR IGNORE INTO schema_migrations (version) VALUES (2);

COMMIT;
