"""B-05 gate measurement: download 3 operator-approved pilot items at lowest quality.

Approved scope: Rumble v4si31n, Rumble v6s6rpl, X 2111327789693739261. Nothing else.
Writes pilot_download_results.csv (sizes, timings, ffprobe verification).
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive.ytdlp import _binary, scrub  # noqa: E402

OUT_DIR = ROOT / "archive" / "pilot"
ITEMS = {"v4si31n", "v6s6rpl", "2111327789693739261"}

def main() -> None:
    rows = [r for r in csv.DictReader((ROOT / "pilot_manifest.csv").open(encoding="utf-8"))
            if r["media_id"] in ITEMS]
    assert len(rows) == 3, rows
    res = []
    for r in rows:
        t0 = time.monotonic()
        p = subprocess.run([_binary(), "-f", "wv*+wa/w", "--no-playlist", "--no-warnings",
                            "-o", str(OUT_DIR / f"{r['platform']}_{r['media_id']}.%(ext)s"),
                            r["url"]], capture_output=True, text=True, errors="replace", timeout=900)
        secs = time.monotonic() - t0
        f = next(iter(OUT_DIR.glob(f"{r['platform']}_{r['media_id']}.*")), None)
        row = {"platform": r["platform"], "media_id": r["media_id"], "rc": p.returncode,
               "seconds": round(secs, 1), "bytes": "", "mbps": "", "ffprobe_dur": "",
               "manifest_dur": r["known_duration_sec"], "height": "", "est_bytes": ""}
        if f and p.returncode == 0:
            size = f.stat().st_size
            j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                                           "-of", "json", str(f)], capture_output=True, text=True).stdout)
            v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
            row.update(bytes=size, mbps=round(size * 8 / secs / 1e6, 2),
                       ffprobe_dur=j["format"].get("duration"), height=v.get("height"))
        else:
            print(scrub(p.stderr)[-300:])
        res.append(row)
        print(row, flush=True)
    with (ROOT / "pilot_download_results.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)

main()
