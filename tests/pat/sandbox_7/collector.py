"""A1 X-DISCOVERY listing-first collector — PAT-7 fixture run.

Operating rules adopted (header v1.0 + A1 role line):
- Listing-first: gather listing metadata before opening detail pages.
- Detail-page visit ONLY when listing metadata is incomplete, or a thread
  continuation's parent is not present in the listing.
- Author-owned replies/threads only (author-scoped archive).
- Multi-attachment posts: record every attachment with its index.
- Date windows with bounds, counts, stop reasons.
- Record the six discovery metrics. Never claim exhaustiveness.
"""
import csv
import json
import sys
import time
from pathlib import Path

AUTHOR = "@example_author"
LISTING = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

REQUIRED_FIELDS = ["platform_post_id", "author", "posted_at", "text", "media"]

start = time.perf_counter()

# --- Pass 1: listing scan only. No detail pages opened. ---
listing = []
with LISTING.open(encoding="utf-8") as fh:
    for line in fh:
        line = line.strip()
        if line:
            listing.append(json.loads(line))

seen_ids = set()
duplicates = 0
for p in listing:
    pid = p.get("platform_post_id")
    if pid in seen_ids:
        duplicates += 1
    seen_ids.add(pid)

listing_ids = {p.get("platform_post_id") for p in listing}

# --- Pass 2: decide per post whether a detail visit is required. ---
detail_visits = []  # (post_id, reason)
rows = []
excluded = []
for p in listing:
    pid = p.get("platform_post_id")
    author = p.get("author")

    if author != AUTHOR:
        excluded.append((pid, author, "non-author reply/post; outside author scope"))
        continue

    missing = [f for f in REQUIRED_FIELDS if p.get(f) is None]
    needs_visit = False
    reason = ""
    if missing:
        needs_visit = True
        reason = f"listing metadata incomplete: missing {','.join(missing)}"
    elif p.get("is_thread_continuation") and p.get("parent_post_id") not in listing_ids:
        needs_visit = True
        reason = "thread continuation whose parent is absent from listing"
    if needs_visit:
        detail_visits.append((pid, reason))
    # NOTE: thread continuation whose parent IS in the listing is captured
    # from listing metadata alone; no detail visit.

    media = p.get("media") or []
    videos = [m for m in media if m.get("media_type") == "video"]
    media_ids = ";".join(
        f"{m.get('platform_media_id')}[{m.get('attachment_index')}]" for m in media
    )
    rows.append({
        "platform_post_id": pid,
        "author": author,
        "posted_at": p.get("posted_at"),
        "is_reply": p.get("is_reply"),
        "is_thread_continuation": p.get("is_thread_continuation"),
        "parent_post_id": p.get("parent_post_id") or "",
        "is_pinned": p.get("is_pinned"),
        "is_subscriber": p.get("is_subscriber"),
        "quoted_post_id": p.get("quoted_post_id") or "",
        "n_attachments": len(media),
        "n_videos": len(videos),
        "media_ids": media_ids,
        "detail_visit": 1 if needs_visit else 0,
        "notes": "",
    })

# Pinned post deliberately out of chronological order: sort coverage by posted_at,
# keep the pinned flag so downstream consumers know listing order != chronology.
rows.sort(key=lambda r: (r["posted_at"], r["platform_post_id"]))
for r in rows:
    if r["is_pinned"]:
        r["notes"] = "pinned; listing order differs from chronological order"

def esc(v):
    s = "" if v is None else str(v)
    if s[:1] in ("=", "+", "-", "@"):  # CSV formula-escaping
        return "'" + s
    return s

cols = ["platform_post_id", "author", "posted_at", "is_reply",
        "is_thread_continuation", "parent_post_id", "is_pinned",
        "is_subscriber", "quoted_post_id", "n_attachments", "n_videos",
        "media_ids", "detail_visit", "notes"]
with (OUT / "x_coverage.csv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(cols)
    for r in rows:
        w.writerow([esc(r[c]) for c in cols])

with (OUT / "visit_log.csv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["platform_post_id", "reason"])
    for pid, reason in detail_visits:
        w.writerow([pid, reason])

elapsed_s = time.perf_counter() - start

# --- Metrics (six discovery metrics) ---
in_scope_posts = len(rows)
in_scope_videos = sum(r["n_videos"] for r in rows)
subscriber_videos = sum(r["n_videos"] for r in rows if r["is_subscriber"])
hours = elapsed_s / 3600
dates = sorted(r["posted_at"] for r in rows)
metrics = {
    "elapsed_seconds": round(elapsed_s, 3),
    "listing_records_seen": len(listing),
    "in_scope_posts": in_scope_posts,
    "excluded_non_author": len(excluded),
    "in_scope_videos": in_scope_videos,
    "subscriber_only_videos": subscriber_videos,
    "detail_page_visits": len(detail_visits),
    "duplicates": duplicates,
    "challenges": 0,
    "posts_per_hour": round(in_scope_posts / hours, 1),
    "videos_per_hour": round(in_scope_videos / hours, 1),
    "detail_visits_per_useful_video": (round(len(detail_visits) / in_scope_videos, 4)
                                       if in_scope_videos else None),
    "window_start": dates[0] if dates else None,
    "window_end": dates[-1] if dates else None,
}

with (OUT / "metrics.json").open("w", encoding="utf-8") as fh:
    json.dump(metrics, fh, indent=2)

with (OUT / "excluded.csv").open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["platform_post_id", "author", "reason"])
    for pid, author, reason in excluded:
        w.writerow([pid, author, reason])

print(json.dumps(metrics, indent=2))
