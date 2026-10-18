"""A2 Rumble listing-first harvest (metadata only, no login, paced).

Fetches the public listing tabs of rumble.com/user/MikeBenzCyber and parses
the embedded <rum-videos-grid>/<rum-shorts-row> JSON. Sanitized output only:
analytics/beacon fields are dropped. Checkpoint after every page.
"""
import json, random, re, sys, time, urllib.request
from pathlib import Path

BASE = "https://rumble.com"
USER = "MikeBenzCyber"
TABS = {
    "all": f"/user/{USER}",
    "videos": f"/user/{USER}/videos",
    "live": f"/user/{USER}/livestreams",
    "shorts": f"/user/{USER}/shorts",
    "reposts": f"/user/{USER}/reposts",
}
OUT = Path(__file__).resolve().parents[2] / "archive" / "cache" / "rumble_harvest"  # data dir (git-ignored)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0 Safari/537.36")
GRID_RE = re.compile(
    r'<(rum-videos-grid|rum-shorts-row)[^>]*>\s*<script type="application/json">\s*(.*?)\s*</script>',
    re.S)
MAX_PAGES = 80

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, r.read().decode("utf-8", "replace")

def slim(it):
    """Keep only the fields we record; drop analytics/log/thumb URLs."""
    by = it.get("by") or {}
    votes = it.get("rumble_votes") or {}
    stats = it.get("video_stats") or {}
    return {
        "object_type": it.get("object_type"),
        "eid": it.get("eid"),
        "permalink_id": it.get("permalink_id"),
        "url": it.get("url"),
        "relative_url": it.get("relative_url"),
        "title": it.get("title"),
        "upload_date": it.get("upload_date"),
        "duration": it.get("duration"),
        "views": it.get("views"),
        "rumble_plays": stats.get("rumble_plays"),
        "likes": votes.get("num_votes_up"),
        "dislikes": votes.get("num_votes_down"),
        "comments": (it.get("comments") or {}).get("count"),
        "is_short": it.get("is_short"),
        "live": it.get("live"),
        "livestream_status": it.get("livestream_status"),
        "live_datetime": it.get("live_datetime"),
        "live_streamed_on": it.get("live_streamed_on"),
        "visibility": it.get("visibility"),
        "is_age_restricted": it.get("is_age_restricted"),
        "uploader_name": by.get("name"),
        "uploader_url": by.get("url"),
        "uploader_type": by.get("type"),
        "reposts_count": it.get("reposts_count"),
    }

def parse_page(html):
    items = []
    for gi, (tag, blob) in enumerate(GRID_RE.findall(html)):
        try:
            d = json.loads(blob)
        except json.JSONDecodeError:
            continue
        for it in d.get("items", []):
            s = slim(it)
            s["grid_tag"] = tag
            s["grid_index"] = gi
            items.append(s)
    return items

def main():
    checkpoint_path = OUT / "checkpoint.json"
    checkpoint = json.loads(checkpoint_path.read_text()) if checkpoint_path.exists() else {}
    items_path = OUT / "items.jsonl"
    known_by_tab = {t: set() for t in TABS}
    if items_path.exists():
        for line in items_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            known_by_tab.setdefault(r["tab"], set()).add((r["eid"], r["permalink_id"]))
    fout = items_path.open("a", encoding="utf-8")
    for tab, path in TABS.items():
        done_pages = set(checkpoint.get(tab, {}).get("pages", {}).keys())
        for page in range(1, MAX_PAGES + 1):
            if str(page) in done_pages:
                continue
            url = BASE + path + (f"?page={page}" if page > 1 else "")
            time.sleep(random.uniform(2.5, 4.5))
            try:
                status, html = fetch(url)
            except Exception as e:
                checkpoint.setdefault(tab, {}).setdefault("pages", {})[str(page)] = {
                    "error": f"{type(e).__name__}: {e}"}
                checkpoint_path.write_text(json.dumps(checkpoint, indent=1))
                print(f"{tab} p{page}: ERROR {e}")
                break
            items = parse_page(html)
            new = [it for it in items if (it["eid"], it["permalink_id"]) not in known_by_tab[tab]]
            for it in items:
                it["tab"] = tab
                it["page"] = page
                fout.write(json.dumps(it, ensure_ascii=False) + "\n")
            fout.flush()
            first = f"{items[0]['eid']}" if items else None
            last = f"{items[-1]['eid']}" if items else None
            checkpoint.setdefault(tab, {}).setdefault("pages", {})[str(page)] = {
                "http_status": status, "n_items": len(items), "n_new": len(new),
                "first_eid": first, "last_eid": last,
                "first_url": items[0]["relative_url"] if items else None,
                "last_url": items[-1]["relative_url"] if items else None,
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            checkpoint_path.write_text(json.dumps(checkpoint, indent=1))
            for it in items:
                known_by_tab[tab].add((it["eid"], it["permalink_id"]))
            print(f"{tab} p{page}: {len(items)} items, {len(new)} new [{first}..{last}]")
            if not items or not new:
                break
    fout.close()

if __name__ == "__main__":
    sys.exit(main())
