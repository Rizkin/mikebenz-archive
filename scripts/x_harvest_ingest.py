"""A1 ingest: harvest outputs -> manifest DB (posts, media, coverage_windows).

Posts come from the cumulative x_coverage.csv; coverage windows from every
tests/harvest/x_harvest_data_pass*.json (written by scripts/x_harvest.py).
Re-running is idempotent and never deletes rows. Initializes the manifest DB if needed, and inserts under the WriterLock:
- posts: one row per harvested post (INSERT OR IGNORE; idempotent)
- media: for posts carrying video, platform='x', status='discovered';
  one row per video attachment when the count is known, else one row with
  attachment_index 0 and failure_reason='attachments_uncertain'
- coverage_windows: one row per tab pass with bounds/counts/stop_reason
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.archive.db import WriterLock, connect, init_db  # noqa: E402

CSV_PATH = PROJECT_ROOT / "x_coverage.csv"
HARVEST_DIR = PROJECT_ROOT / "tests" / "harvest"
DB_PATH = PROJECT_ROOT / "archive" / "manifest.sqlite3"
PLATFORM = "x"


def main() -> int:
    posts = []
    for row in csv.DictReader(CSV_PATH.open(encoding="utf-8")):
        for k in ("has_video", "attachment_count", "is_reply", "is_pinned",
                  "subscriber_locked", "detail_visited"):
            row[k] = int(row[k] or 0)
        posts.append(row)
    windows = []
    for f in sorted(HARVEST_DIR.glob("x_harvest_data_pass*.json")):
        windows += json.loads(f.read_text(encoding="utf-8"))["windows"]

    init_db(DB_PATH)
    with WriterLock(DB_PATH):
        conn = connect(DB_PATH)
        try:
            with conn:
                n_posts = 0
                for p in posts:
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO posts (platform, platform_post_id, author,"
                        " posted_at, text, is_reply, is_pinned, is_subscriber,"
                        " parent_post_id, discovery_method, raw_metadata_json)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (PLATFORM, p["post_id"], "MikeBenzCyber", p["posted_at"] or None,
                         p["text_snippet"], p["is_reply"], p["is_pinned"],
                         p["subscriber_locked"], p["parent_post_id"] or None,
                         "a1_listing_harvest",
                         json.dumps({"tab": p["tab"], "url": p["url"],
                                     "attachment_count": p["attachment_count"],
                                     "detail_visited": p["detail_visited"]})),
                    )
                    n_posts += cur.rowcount

                n_media = 0
                # X renders the video player INSIDE a tweetPhoto container, so
                # attachment_count over-counts video posts. The true attachment
                # count is NOT known from the listing -> exactly one media row
                # per video post (attachment_index 0, media_type 'video'), with
                # failure_reason='attachments_uncertain' when count != 1.
                for p in posts:
                    if not p["has_video"]:
                        continue
                    row = conn.execute(
                        "SELECT id FROM posts WHERE platform=? AND platform_post_id=?",
                        (PLATFORM, p["post_id"]),
                    ).fetchone()
                    post_pk = row[0] if row else None
                    n_attach = int(p["attachment_count"]) if p["attachment_count"] else 0
                    uncertain = n_attach != 1
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO media (platform, platform_media_id, post_id,"
                        " attachment_index, media_type, canonical_page_url, status,"
                        " caption_availability, failure_reason)"
                        " VALUES (?,?,?,?,?,?,?,?,?)",
                        (PLATFORM, p["post_id"], post_pk, 0, "video",
                         p["url"], "discovered", "unknown",
                         "attachments_uncertain" if uncertain else None),
                    )
                    n_media += cur.rowcount

                for w in windows:
                    if conn.execute(
                        "SELECT 1 FROM coverage_windows WHERE platform=? AND window_start=?"
                        " AND window_end=? AND stop_reason IS ? AND posts_observed=?",
                        (PLATFORM, w["window_start"] or "", w["window_end"] or "",
                         w["stop_reason"], w["posts_observed"])).fetchone():
                        continue
                    conn.execute(
                        "INSERT INTO coverage_windows (platform, window_start, window_end,"
                        " stop_reason, posts_observed) VALUES (?,?,?,?,?)",
                        (PLATFORM, w["window_start"] or "", w["window_end"] or "",
                         w["stop_reason"], w["posts_observed"]),
                    )

                counts = {
                    "posts_total": conn.execute(
                        "SELECT COUNT(*) FROM posts WHERE platform='x'").fetchone()[0],
                    "posts_subscriber": conn.execute(
                        "SELECT COUNT(*) FROM posts WHERE platform='x' AND is_subscriber=1").fetchone()[0],
                    "media_discovered": conn.execute(
                        "SELECT COUNT(*) FROM media WHERE platform='x' AND status='discovered'").fetchone()[0],
                    "coverage_windows": conn.execute(
                        "SELECT COUNT(*) FROM coverage_windows WHERE platform='x'").fetchone()[0],
                }
            print(json.dumps({"inserted_posts": n_posts, "inserted_media": n_media,
                              "db_counts": counts}, indent=2))
        finally:
            conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
