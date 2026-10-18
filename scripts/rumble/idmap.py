"""Fetch each harvested item's watch page (paced) to map embed/extractor ID.

The watch page JSON-LD contains "embedUrl":"https://rumble.com/embed/<vID>/"
where <vID> is the ID yt-dlp's RumbleEmbed extractor reports. Metadata only.
Output: idmap.jsonl (one line per item, resumable).
"""
import http.cookiejar, json, random, re, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "archive" / "cache" / "rumble_harvest"  # data dir (git-ignored)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0 Safari/537.36")
EMBED_RE = re.compile(r'rumble\.com/embed/([a-zA-Z0-9_-]+)/?["\\]')

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
opener.addheaders = [("User-Agent", UA), ("Accept-Language", "en-US,en;q=0.9")]

rows = [json.loads(l) for l in (HERE / "items.jsonl").read_text(encoding="utf-8").splitlines()]
uniq = {}
for r in rows:
    uniq.setdefault(r["eid"], r)

out_path = HERE / "idmap.jsonl"
done = set()
if out_path.exists():
    for l in out_path.read_text(encoding="utf-8").splitlines():
        done.add(json.loads(l)["eid"])

fout = out_path.open("a", encoding="utf-8")
todo = [r for r in uniq.values() if r["eid"] not in done]
print(f"{len(todo)} items to map")
for i, r in enumerate(todo, 1):
    url = r["url"]
    rec = {"eid": r["eid"], "permalink_id": r["permalink_id"], "watch_url": url}
    time.sleep(random.uniform(2.5, 4.5))
    try:
        with opener.open(url, timeout=30) as resp:
            html = resp.read().decode("utf-8", "replace")
            rec["http_status"] = resp.status
        m = EMBED_RE.search(html)
        rec["extractor_id"] = m.group(1) if m else None
        if not m:
            rec["note"] = "embedUrl not found in watch page"
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"
    fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
    fout.flush()
    if i % 20 == 0 or i == len(todo):
        print(f"{i}/{len(todo)} done")
fout.close()
print("mapping complete")
