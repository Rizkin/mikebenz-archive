"""Build rumble_coverage.csv and insert manifest rows from harvest artifacts."""
import csv, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.archive.db import WriterLock, connect

HERE = Path(__file__).resolve().parents[2] / "archive" / "cache" / "rumble_harvest"  # data dir (git-ignored)
ROOT = HERE.parents[2]
DB = ROOT / "archive" / "manifest.sqlite3"
CSV_OUT = ROOT / "rumble_coverage.csv"

# Caption availability sampled via yt-dlp -J on 5 items (2026-10-14).
# Keyed by permalink_id (watch-URL slug).
CAPTIONS = {
    "v7gneky": "en-auto",   # CATCHING UP
    "v75sdjc": "en-auto",   # The Blob Is Going CRAZY Over This (B-04 probe VOD)
    "v2t4bha": "none",      # Censorship Industry Decoded Ep. 1 (oldest, 2023)
    "v5e1mzf": "none",      # I Am Calling On Congress (2024)
    "v593e17": "untested",  # short: yt-dlp fell back to Generic extractor
}

rows = [json.loads(l) for l in (HERE / "items.jsonl").read_text(encoding="utf-8").splitlines()]
idmap = {json.loads(l)["eid"]: json.loads(l)
         for l in (HERE / "idmap.jsonl").read_text(encoding="utf-8").splitlines()}

# Keep first-seen per eid but merge tab membership.
# The shorts tab only paginates page 1; pages >= 2 fall back to the main
# listing (artifact), so only page-1 shorts rows count as genuine membership.
items = {}
for r in rows:
    if r["tab"] == "shorts" and r.get("page", 1) > 1:
        continue
    if r["eid"] not in items:
        items[r["eid"]] = dict(r, tabs=[])
    items[r["eid"]]["tabs"].append(r["tab"])

# order: All-tab order, then shorts-only extras
order = [r["eid"] for r in rows if r["tab"] == "all"]
order += [e for e in items if e not in set(order)]

out_rows = []
for eid in order:
    it = items[eid]
    tabs = sorted(set(it["tabs"]))
    m = idmap.get(eid, {})
    is_live_tab = "live" in tabs
    live_status = "was_live" if (is_live_tab or it.get("livestream_status") == 0) else "not_live"
    cap = CAPTIONS.get(it.get("permalink_id") or "", "untested")
    upload = (it.get("upload_date") or "")[:10]
    out_rows.append({
        "rumble_id": m.get("extractor_id") or it.get("permalink_id") or "",
        "watch_url": it.get("url") or "",
        "embed_id": eid,
        "title": it.get("title") or "",
        "upload_date": upload,
        "duration_sec": it.get("duration") if it.get("duration") is not None else "",
        "live_status": live_status,
        "tab_found_in": ";".join(tabs),
        "excluded": 0,
        "exclusion_reason": "",
        "caption_availability": cap,
        "view_count": it.get("views") if it.get("views") is not None else "",
        "like_count": it.get("likes") if it.get("likes") is not None else "",
    })

fields = ["rumble_id", "watch_url", "embed_id", "title", "upload_date",
          "duration_sec", "live_status", "tab_found_in", "excluded",
          "exclusion_reason", "caption_availability", "view_count", "like_count"]
with CSV_OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(out_rows)
print(f"wrote {CSV_OUT} ({len(out_rows)} rows)")

dates = sorted(r["upload_date"] for r in out_rows if r["upload_date"])
with WriterLock(DB):
    conn = connect(DB)
    try:
        for r in out_rows:
            conn.execute(
                "INSERT OR IGNORE INTO media (platform, platform_media_id, post_id,"
                " attachment_index, media_type, canonical_page_url, status,"
                " caption_availability, duration_sec)"
                " VALUES ('rumble', ?, NULL, 0, 'video', ?, 'discovered', ?, ?)",
                (r["rumble_id"], r["watch_url"],
                 None if r["caption_availability"] == "untested" else r["caption_availability"],
                 r["duration_sec"] if r["duration_sec"] != "" else None))
        conn.execute(
            "INSERT INTO coverage_windows (platform, window_start, window_end,"
            " stop_reason, posts_observed) VALUES ('rumble', ?, ?, ?, ?)",
            (dates[0], dates[-1],
             "listing exhausted: all+videos tabs paginated to HTTP 404 (page 10);"
             " live tab 1 page (10 items); shorts tab 1 item; reposts tab empty",
             len(out_rows)))
        conn.commit()
        n = conn.execute("SELECT COUNT(*) FROM media WHERE platform='rumble'").fetchone()[0]
        print(f"media rows for rumble: {n}")
    finally:
        conn.close()
