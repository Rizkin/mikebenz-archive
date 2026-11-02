-- 0004_scenario.sql - scenario ("game files") extraction: topic clusters of transcripts + per-cluster model passes.
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS scenario_clusters (
    id          INTEGER PRIMARY KEY,
    label       TEXT,
    n_words     INTEGER NOT NULL,
    media_ids   TEXT NOT NULL              -- JSON list of media ids, in prompt order (T1..Tn)
);

CREATE TABLE IF NOT EXISTS scenario_passes (
    id            INTEGER PRIMARY KEY,
    cluster_id    INTEGER NOT NULL REFERENCES scenario_clusters (id),
    provider      TEXT NOT NULL,           -- 'kimi' | 'glm'
    model         TEXT,
    status        TEXT NOT NULL CHECK (status IN ('claimed', 'ok', 'failed')),
    claimed_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    finished_at   TEXT,
    latency_sec   REAL,
    n_calls       INTEGER DEFAULT 0,       -- 1 + number of "continue" calls
    error         TEXT,
    result_yaml   TEXT,
    UNIQUE (cluster_id, provider)
);

CREATE INDEX IF NOT EXISTS idx_scenario_pass_status ON scenario_passes (status);

INSERT OR IGNORE INTO schema_migrations (version) VALUES (4);

COMMIT;
