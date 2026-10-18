"""B-05: select a 12-item pilot spread across categories from the manifest DB.

Read-only. Links and metadata only; every item starts `untested`.
Output: pilot_manifest.csv
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "archive" / "manifest.sqlite3"
OUT = ROOT / "pilot_manifest.csv"

Q_RUMBLE = """SELECT 'rumble', platform_media_id, canonical_page_url, duration_sec, 0, NULL
FROM media WHERE platform='rumble' {where} ORDER BY {order} LIMIT {n}"""
Q_X = """SELECT 'x', m.platform_media_id, m.canonical_page_url, m.duration_sec,
  p.is_subscriber, p.posted_at
FROM media m JOIN posts p ON p.id=m.post_id
WHERE m.platform='x' AND p.is_subscriber={sub} ORDER BY {order} LIMIT {n}"""

PLAN = [  # (category, query)
    ("rumble_short_<10min", Q_RUMBLE.format(where="AND duration_sec<600", order="duration_sec DESC", n=2)),
    ("rumble_mid_10-60min", Q_RUMBLE.format(where="AND duration_sec BETWEEN 600 AND 3600", order="ABS(duration_sec-1800)", n=2)),
    ("rumble_long_>60min", Q_RUMBLE.format(where="AND duration_sec>3600", order="duration_sec", n=2)),
    ("x_public_recent", Q_X.format(sub=0, order="p.posted_at DESC", n=2)),
    ("x_public_oldest_seen", Q_X.format(sub=0, order="p.posted_at ASC", n=2)),
    ("x_subscriber", Q_X.format(sub=1, order="p.posted_at DESC", n=2)),
]


def main() -> None:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows, seen = [], set()
    for cat, q in PLAN:
        for r in c.execute(q):
            if (r[0], r[1]) not in seen:
                seen.add((r[0], r[1]))
                rows.append((cat, *r))
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["category", "platform", "media_id", "url", "known_duration_sec",
                    "subscriber", "posted_at", "test_status"])
        for r in rows:
            w.writerow([*r, "untested"])
    print(f"{len(rows)} items -> {OUT}")


if __name__ == "__main__":
    main()
