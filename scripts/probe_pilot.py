"""B-05 probe: metadata-only yt-dlp (-J --skip-download) over pilot_manifest.csv.

No media bytes are requested. Subscriber items use a throwaway COPY of the
cookie jar (yt-dlp may rewrite jars); the copy is deleted afterwards.
Output: pilot_probe_results.csv (sanitized: no URLs of media, no tokens).
Lowest-quality selector is the one planned for downloads (D-011): wv*+wa/w.
"""
from __future__ import annotations

import csv
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive.ytdlp import _binary, classify_error, engine_version, scrub  # noqa: E402

JAR = ROOT / "archive" / "cache" / "cookies" / "session_cookies.txt"
SELECTOR = "wv*+wa/w"
OUT = ROOT / "pilot_probe_results.csv"


def size_of(f: dict, dur: float | None) -> float | None:
    s = f.get("filesize") or f.get("filesize_approx")
    if s:
        return s
    if f.get("tbr") and dur:
        return f["tbr"] * 1000 / 8 * dur
    return None


def lowest(info: dict) -> tuple[int | None, float | None, str]:
    """Estimate (height, bytes, how) for the wv*+wa selection."""
    fmts = info.get("formats") or []
    dur = info.get("duration")
    vids = [f for f in fmts if f.get("vcodec") != "none" and (f.get("height") or f.get("vcodec"))]
    auds = [f for f in fmts if f.get("acodec") not in (None, "none") and f.get("vcodec") == "none"]
    if not vids:
        return None, None, "no_formats"
    v = min(vids, key=lambda f: (f.get("height") or 10**6, f.get("tbr") or 10**6))
    total, how = size_of(v, dur) or 0, "exact_or_tbr"
    if v.get("acodec") in (None, "none") and auds:
        a = min(auds, key=lambda f: f.get("tbr") or 10**6)
        total += size_of(a, dur) or 0
    return v.get("height"), (total or None), how


def main() -> None:
    rows = list(csv.DictReader((ROOT / "pilot_manifest.csv").open(encoding="utf-8")))
    tmp = Path(tempfile.mkdtemp(prefix="jar_"))
    jar_copy = None
    if JAR.exists():
        jar_copy = tmp / "jar.txt"
        shutil.copy(JAR, jar_copy)
        jar_copy.chmod(0o600)
    out = []
    try:
        for i, r in enumerate(rows):
            args = [_binary(), "-J", "--skip-download", "--no-playlist", "--no-warnings"]
            auth = r["subscriber"] == "1" and jar_copy
            if auth:
                args += ["--cookies", str(jar_copy)]
            args.append(r["url"])
            t0 = time.monotonic()
            p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=180)
            took = round(time.monotonic() - t0, 1)
            res = {"category": r["category"], "platform": r["platform"], "media_id": r["media_id"],
                   "subscriber": r["subscriber"], "authenticated_probe": int(bool(auth)),
                   "probe_seconds": took, "outcome": "ok" if p.returncode == 0 else "failed",
                   "error_class": "", "duration_sec": "", "n_formats": "", "heights": "",
                   "lowest_height": "", "est_lowest_bytes": "", "captions": "", "live_status": ""}
            if p.returncode == 0:
                info = json.loads(p.stdout)
                h, b, _ = lowest(info)
                res.update(duration_sec=info.get("duration") or "",
                           n_formats=len(info.get("formats") or []),
                           heights="|".join(str(x) for x in sorted({f.get("height") for f in info.get("formats") or [] if f.get("height")})),
                           lowest_height=h or "", est_lowest_bytes=int(b) if b else "",
                           captions=",".join(sorted((info.get("subtitles") or {}))) or "none",
                           live_status=info.get("live_status") or "")
            else:
                res["error_class"] = classify_error(p.stderr)[0] or "unknown"
                print(f"[{i}] {r['media_id']}: {scrub(p.stderr)[-200:]}", file=sys.stderr)
            out.append(res)
            print(f"[{i+1}/{len(rows)}] {r['platform']} {r['media_id']} {res['outcome']} {res['error_class']}", flush=True)
            time.sleep(random.uniform(3, 6))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"yt-dlp {engine_version()}; wrote {OUT}")


if __name__ == "__main__":
    main()
