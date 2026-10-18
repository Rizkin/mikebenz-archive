import http.cookiejar, json, random, re, time, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parents[2] / "archive" / "cache" / "rumble_harvest"  # data dir (git-ignored)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/140.0 Safari/537.36")
EMBED_RE = re.compile(r'rumble\.com/embed/([a-zA-Z0-9_-]+)/?["\\]')
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
opener.addheaders = [("User-Agent", UA)]
lines = [json.loads(l) for l in (HERE / 'idmap.jsonl').read_text(encoding='utf-8').splitlines()]
for r in lines:
    if not r.get('error'):
        continue
    time.sleep(random.uniform(2.5, 4.5))
    try:
        with opener.open(r['watch_url'], timeout=45) as resp:
            html = resp.read().decode('utf-8', 'replace')
            r['http_status'] = resp.status
        m = EMBED_RE.search(html)
        r['extractor_id'] = m.group(1) if m else None
        r.pop('error', None)
        print('retry OK:', r['permalink_id'], '->', r['extractor_id'])
    except Exception as e:
        r['error'] = f"{type(e).__name__}: {e}"
        print('retry FAIL:', r['permalink_id'], str(e)[:80])
(HERE / 'idmap.jsonl').write_text(
    '\n'.join(json.dumps(r, ensure_ascii=False) for r in lines) + '\n', encoding='utf-8')
print('rewrote idmap.jsonl')
