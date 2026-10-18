"""Transcript step 1: fetch platform captions (no media bytes) into the manifest.

For each item in a manifest CSV (default pilot_manifest.csv; platform/media_id/url/
subscriber columns): yt-dlp --skip-download --write-subs --write-auto-subs.
Raw VTT is kept under archive/captions/; parsed segments go to
transcripts(origin='caption') + transcript_segments. Manual captions are
preferred over auto; `model` records 'auto' vs 'manual' for later quality choices.
Items without captions are reported as `no_caption` (ASR fallback queue).
Subscriber items use a throwaway COPY of the cookie jar.
"""
from __future__ import annotations

import argparse
import csv
import html
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive.db import WriterLock, connect  # noqa: E402
from src.archive.ytdlp import _binary, classify_error, engine_version, scrub  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
JAR = ROOT / "archive" / "cache" / "cookies" / "session_cookies.txt"
CAP_DIR = ROOT / "archive" / "captions"
OUT = ROOT / "caption_fetch_results.csv"

CUE = re.compile(r"(\d+):(\d\d):(\d\d)[.,](\d+) --> (\d+):(\d\d):(\d\d)[.,](\d+)")
TAG = re.compile(r"<[^>]+>")


def _sec(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000


def parse_vtt(text: str) -> list[tuple[float, float, str]]:
    segs, cur = [], None
    for line in text.splitlines():
        m = CUE.search(line)
        if m:
            if cur and cur[2]:
                segs.append(cur)
            cur = [_sec(*m.group(1, 2, 3, 4)), _sec(*m.group(5, 6, 7, 8)), ""]
        elif cur is not None and line.strip() and not line.startswith(("NOTE", "WEBVTT")):
            t = html.unescape(TAG.sub("", line)).strip()
            if t:
                cur[2] = (cur[2] + " " + t).strip()
    if cur and cur[2]:
        segs.append(cur)
    out = []  # drop exact consecutive repeats (rolling captions)
    for s in segs:
        if out and out[-1][2] == s[2]:
            out[-1] = (out[-1][0], s[1], s[2])
        else:
            out.append(tuple(s))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(ROOT / "pilot_manifest.csv"))
    args = ap.parse_args()
    rows = list(csv.DictReader(open(args.manifest, encoding="utf-8")))
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="jar_"))
    jar = None
    if JAR.exists():
        jar = tmp / "jar.txt"
        shutil.copy(JAR, jar)
        jar.chmod(0o600)
    results = []
    try:
        for i, r in enumerate(rows):
            stem = CAP_DIR / f"{r['platform']}_{r['media_id']}"
            for old in CAP_DIR.glob(stem.name + ".*"):
                old.unlink()
            cmd = [_binary(), "--skip-download", "--write-subs", "--write-auto-subs",
                   "--sub-langs", "en.*,en", "--sub-format", "vtt", "--no-playlist",
                   "--no-warnings", "-o", str(stem)]
            if r["subscriber"] == "1" and jar:
                cmd += ["--cookies", str(jar)]
            p = subprocess.run(cmd + [r["url"]], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180)
            files = sorted(CAP_DIR.glob(stem.name + ".*.vtt"))
            manual = [f for f in files if "auto" not in f.name]
            pick = (manual or files or [None])[0]
            res = {"platform": r["platform"], "media_id": r["media_id"], "category": r["category"],
                   "outcome": "", "kind": "", "segments": "", "caption_end_sec": "", "error_class": ""}
            if p.returncode != 0:
                res.update(outcome="failed", error_class=classify_error(p.stderr)[0] or "unknown")
                print(scrub(p.stderr)[-200:], file=sys.stderr)
            elif not pick:
                res["outcome"] = "no_caption"
            else:
                segs = parse_vtt(pick.read_text(encoding="utf-8", errors="replace"))
                kind = "auto" if "auto" in pick.name else "manual"
                res.update(outcome="ok", kind=kind, segments=len(segs),
                           caption_end_sec=round(segs[-1][1], 1) if segs else "")
                with WriterLock(DB):
                    conn = connect(DB)
                    try:
                        with conn:
                            mid = conn.execute("SELECT id FROM media WHERE platform=? AND platform_media_id=?",
                                               (r["platform"], r["media_id"])).fetchone()
                            if mid is None:
                                res["outcome"] = "media_not_in_db"
                            else:
                                conn.execute("UPDATE transcripts SET status='superseded' WHERE media_id=? AND origin='caption'", (mid[0],))
                                tid = conn.execute(
                                    "INSERT INTO transcripts (media_id, origin, language, engine, engine_version, model, raw_path)"
                                    " VALUES (?,?,?,?,?,?,?)",
                                    (mid[0], "caption", "en", "yt-dlp", engine_version(), kind,
                                     str(pick.relative_to(ROOT / "archive")))).lastrowid
                                conn.executemany(
                                    "INSERT INTO transcript_segments (transcript_id, seq, start_sec, end_sec, text) VALUES (?,?,?,?,?)",
                                    [(tid, n, a, b, t) for n, (a, b, t) in enumerate(segs)])
                                conn.execute("UPDATE media SET caption_availability='available' WHERE id=?", (mid[0],))
                    finally:
                        conn.close()
            results.append(res)
            print(f"[{i+1}/{len(rows)}] {res['platform']} {res['media_id']} {res['outcome']} {res['kind']} {res['segments']}", flush=True)
            time.sleep(random.uniform(3, 6))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)


if __name__ == "__main__":
    main()
