-- 0003_kg_graph.sql - global (cross-chunk, cross-video) graph built by scripts/kg_merge.py.
-- Derived data: kg_merge.py drops and rebuilds these three tables each run.
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS kg_entities (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    type          TEXT NOT NULL,
    description   TEXT,
    aliases_json  TEXT,
    n_mentions    INTEGER NOT NULL,
    n_videos      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS kg_entity_mentions (
    entity_id INTEGER NOT NULL REFERENCES kg_entities (id),
    chunk_id  INTEGER NOT NULL REFERENCES kg_chunks (id),
    local_id  TEXT,
    surface   TEXT
);

CREATE TABLE IF NOT EXISTS kg_edges (
    id            INTEGER PRIMARY KEY,
    src_id        INTEGER NOT NULL REFERENCES kg_entities (id),
    tgt_id        INTEGER NOT NULL REFERENCES kg_entities (id),
    type          TEXT NOT NULL,
    n_mentions    INTEGER NOT NULL,
    n_videos      INTEGER NOT NULL,
    confidence    TEXT,
    evidence_json TEXT,                 -- up to 3 [{chunk_id, media_id, t, quote}]
    UNIQUE (src_id, tgt_id, type)
);

CREATE INDEX IF NOT EXISTS idx_kg_mentions_entity ON kg_entity_mentions (entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_edges_src ON kg_edges (src_id);
CREATE INDEX IF NOT EXISTS idx_kg_edges_tgt ON kg_edges (tgt_id);

INSERT OR IGNORE INTO schema_migrations (version) VALUES (3);

COMMIT;
