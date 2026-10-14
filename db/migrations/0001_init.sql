-- 0001_init.sql — initial manifest schema. Idempotent: safe to re-run.
-- Applied by src/archive/db.py::migrate inside its own transaction.

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS sources (
    id          INTEGER PRIMARY KEY,
    kind        TEXT NOT NULL,
    url         TEXT NOT NULL UNIQUE,
    label       TEXT,
    redacted    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS posts (
    id                      INTEGER PRIMARY KEY,
    platform                TEXT NOT NULL,
    platform_post_id        TEXT NOT NULL,
    author                  TEXT,
    posted_at               TEXT,
    text                    TEXT,
    is_reply                INTEGER NOT NULL DEFAULT 0,
    is_thread_continuation  INTEGER NOT NULL DEFAULT 0,
    is_pinned               INTEGER NOT NULL DEFAULT 0,
    is_subscriber           INTEGER NOT NULL DEFAULT 0,
    parent_post_id          TEXT,
    discovered_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    discovery_method        TEXT,
    raw_metadata_json       TEXT,
    UNIQUE (platform, platform_post_id)
);

CREATE TABLE IF NOT EXISTS media (
    id                   INTEGER PRIMARY KEY,
    platform             TEXT NOT NULL,
    platform_media_id    TEXT NOT NULL,
    post_id              INTEGER REFERENCES posts (id),
    attachment_index     INTEGER NOT NULL DEFAULT 0,
    media_type           TEXT,
    canonical_page_url   TEXT,
    status               TEXT NOT NULL DEFAULT 'discovered'
                         CHECK (status IN ('discovered', 'queued', 'downloading',
                                           'downloaded', 'verified', 'failed',
                                           'unavailable')),
    caption_availability TEXT,
    sha256               TEXT,
    duration_sec         REAL,
    width                INTEGER,
    height               INTEGER,
    size_bytes           INTEGER,
    local_path           TEXT,
    failure_reason       TEXT,
    created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (platform, platform_media_id, attachment_index)
);

CREATE TABLE IF NOT EXISTS download_attempts (
    id               INTEGER PRIMARY KEY,
    media_id         INTEGER NOT NULL REFERENCES media (id),
    started_at       TEXT,
    finished_at      TEXT,
    engine           TEXT,
    engine_version   TEXT,
    outcome          TEXT,
    http_status      INTEGER,
    bytes_downloaded INTEGER,
    error_class      TEXT
);

CREATE TABLE IF NOT EXISTS transcripts (
    id            INTEGER PRIMARY KEY,
    media_id      INTEGER NOT NULL REFERENCES media (id),
    origin        TEXT NOT NULL
                  CHECK (origin IN ('caption', 'asr', 'correction_overlay')),
    language      TEXT,
    engine        TEXT,
    engine_version TEXT,
    model         TEXT,
    compute_type  TEXT,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    raw_path      TEXT,
    status        TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS transcript_segments (
    id            INTEGER PRIMARY KEY,
    transcript_id INTEGER NOT NULL REFERENCES transcripts (id),
    seq           INTEGER NOT NULL,
    start_sec     REAL,
    end_sec       REAL,
    speaker       TEXT NOT NULL DEFAULT 'UNKNOWN',
    text          TEXT,
    UNIQUE (transcript_id, seq)
);

CREATE TABLE IF NOT EXISTS storage_ledger (
    id          INTEGER PRIMARY KEY,
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    category    TEXT NOT NULL
                CHECK (category IN ('video', 'partial', 'cache', 'model',
                                    'export', 'other')),
    bytes       INTEGER NOT NULL,
    note        TEXT
);

CREATE TABLE IF NOT EXISTS dedup_decisions (
    id          INTEGER PRIMARY KEY,
    media_id_a  INTEGER NOT NULL REFERENCES media (id),
    media_id_b  INTEGER NOT NULL REFERENCES media (id),
    decision    TEXT NOT NULL CHECK (decision IN ('same', 'distinct', 'ambiguous')),
    decided_by  TEXT,
    rationale   TEXT,
    decided_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS coverage_windows (
    id             INTEGER PRIMARY KEY,
    platform       TEXT NOT NULL,
    window_start   TEXT NOT NULL,
    window_end     TEXT NOT NULL,
    stop_reason    TEXT,
    posts_observed INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS operator_actions (
    id          INTEGER PRIMARY KEY,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    kind        TEXT NOT NULL,
    description TEXT,
    resolved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_media_status ON media (status);
CREATE INDEX IF NOT EXISTS idx_media_post_id ON media (post_id);
CREATE INDEX IF NOT EXISTS idx_posts_platform_id ON posts (platform, platform_post_id);
CREATE INDEX IF NOT EXISTS idx_attempts_media_id ON download_attempts (media_id);
CREATE INDEX IF NOT EXISTS idx_transcripts_media_id ON transcripts (media_id);
CREATE INDEX IF NOT EXISTS idx_segments_transcript_id ON transcript_segments (transcript_id);
CREATE INDEX IF NOT EXISTS idx_coverage_platform ON coverage_windows (platform, window_start);

-- Redacted placeholder seed rows (fixtures only, no real URLs).
INSERT OR IGNORE INTO sources (kind, url, label, redacted) VALUES
    ('x_profile',   'https://example.com/redacted/x-profile-seed',   'REDACTED X profile seed',   1),
    ('rumble_user', 'https://example.com/redacted/rumble-user-seed', 'REDACTED Rumble user seed', 1);

INSERT OR IGNORE INTO schema_migrations (version) VALUES (1);

COMMIT;
