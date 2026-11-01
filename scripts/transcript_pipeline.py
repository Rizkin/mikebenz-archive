"""Transcript pipeline: platform captions if present, else audio -> Whisper.

Per media item (videos >= MIN_DURATION only; shorter are ignored):
  1. probe   yt-dlp -J (metadata only) when duration/caption info is unknown
  2. caption present  -> fetch VTT, store transcripts(origin='caption')
  3. no caption       -> lowest-quality fetch, faster-whisper, store origin='asr',
                         delete the media file afterwards
Order: X subscriber-only first (highest priority), then X public, then Rumble.
Idempotent: items with an active transcript are skipped; safe to re-run/resume.

Guardrails: a real run over the archive needs the operator's Gate B marker
(src/archive/guards.require_gate_b); disk admission control (D-009) runs before
every media fetch. `--manifest CSV` restricts to listed items (pilot) and is the
only mode allowed without Gate B. `--dry-run` is offline and prints the plan.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_captions import parse_vtt  # noqa: E402
from src.archive import guards  # noqa: E402
from src.archive.db import WriterLock, WriterLockError, connect  # noqa: E402
from src.archive.ytdlp import _binary, classify_error, engine_version, scrub  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
JAR = ROOT / "archive" / "cache" / "cookies" / "session_cookies.txt"
CAP_DIR = ROOT / "archive" / "captions"
PART_DIR = ROOT / "archive" / "partials"
MIN_DURATION = 15 * 60          # operator constraint: ignore videos <= 15 min
ASR_FORMAT = "wa/w"             # transcripts only: lowest audio, else worst combined (D-011)
STOP_AFTER_BLOCKS = 3           # consecutive rate-limit/login signals -> stop (operator boundary)
BLOCK_CLASSES = {"rate_limited", "login_required"}


@dataclass
class Item:
    media_id: int
    platform: str
    pid: str
    url: str
    subscriber: int
    duration: float | None
    captions: str | None        # 'available' | 'none' | None (unknown)


def priority(it: Item) -> tuple:
    """X subscriber first, then X public, then Rumble; longest first within a tier."""
    tier = 0 if (it.platform == "x" and it.subscriber) else 1 if it.platform == "x" else 2
    return (tier, -(it.duration or 0))


def decide(it: Item, min_duration: float = MIN_DURATION) -> str:
    """Pure routing: 'probe' | 'skip_short' | 'captions' | 'asr'."""
    if it.duration is not None and it.duration < min_duration:
        return "skip_short"              # known short: no network call needed
    if it.duration is None or it.captions is None:
        return "probe"
    return "captions" if it.captions == "available" else "asr"


def load_items(conn, manifest: str | None) -> list[Item]:
    only = None
    if manifest:
        only = {(r["platform"], r["media_id"]) for r in csv.DictReader(open(manifest, encoding="utf-8"))}
    rows = conn.execute(
        "SELECT m.id, m.platform, m.platform_media_id, m.canonical_page_url, COALESCE(p.is_subscriber,0),"
        " m.duration_sec, m.caption_availability, m.failure_reason FROM media m"
        " LEFT JOIN posts p ON p.id = m.post_id"
        " WHERE m.status IN ('discovered','queued','failed')"
        " AND NOT EXISTS (SELECT 1 FROM transcripts t WHERE t.media_id=m.id AND t.status='active')").fetchall()
    items = []
    for mid, plat, pid, url, sub, dur, cap, fail in rows:
        if only is not None and (plat, pid) not in only:
            continue
        if fail in ("no_video", "no_duration"):      # established non-video / no-duration media are never retried
            continue
        # 'unknown'/NULL caption info means we have not probed this item yet
        items.append(Item(mid, plat, pid, url, sub, dur, cap if cap in ("available", "none") else None))
    return sorted(items, key=priority)


def plan_summary(items: list[Item]) -> str:
    c: Counter = Counter()
    for it in items:
        tier = "x_subscriber" if (it.platform == "x" and it.subscriber) else it.platform
        c[(tier, decide(it))] += 1
    lines = [f"{len(items)} pending media items (no active transcript); min duration {MIN_DURATION//60} min"]
    for tier in ("x_subscriber", "x", "rumble"):
        parts = [f"{a}={c[(tier, a)]}" for a in ("probe", "skip_short", "captions", "asr") if c[(tier, a)]]
        if parts:
            lines.append(f"  {tier:13s} " + ", ".join(parts))
    lines.append("  (probe = duration/caption info still unknown; resolved by a metadata-only yt-dlp call)")
    return "\n".join(lines)


# --- DB writes -------------------------------------------------------------

def _write(fn):
    """Run fn in a transaction under the single-writer lock; wait for other workers."""
    for attempt in range(600):                      # ~up to 5 min of contention
        try:
            lock = WriterLock(DB).acquire()
            break
        except WriterLockError:
            time.sleep(random.uniform(0.2, 0.8))
    else:
        raise WriterLockError("writer lock busy for 5 min")
    try:
        conn = connect(DB)
        try:
            with conn:
                return fn(conn)
        finally:
            conn.close()
    finally:
        lock.release()


GPU_LOCK = ROOT / "archive" / "gpu.lock"
ASR = {"mode": "local", "cloud_model": "openai/whisper-large-v3-turbo", "parallel": 3, "fragments": 12}


def gpu_transcribe(media: str, model: str, compute: str):
    """One Whisper job at a time across all workers (4 GB VRAM)."""
    import fcntl
    import transcribe                              # re-execs once to expose the CUDA wheels
    with open(GPU_LOCK, "a+b") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)    # blocking
        try:
            return transcribe.transcribe(media, model, compute), transcribe._version()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def record_probe(it: Item, info: dict | None, error: str | None) -> None:
    def fn(c):
        if error:
            c.execute("UPDATE media SET failure_reason=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?", (error, it.media_id))
            return
        fmts = info.get("formats") or []
        if not fmts and not info.get("duration"):
            c.execute("UPDATE media SET status='unavailable', failure_reason='no_video' WHERE id=?", (it.media_id,))
            return
        subs = info.get("subtitles") or {}
        auto = info.get("automatic_captions") or {}
        has = any(k.startswith("en") for k in list(subs) + list(auto))
        heights = [f.get("height") for f in fmts if f.get("height")]
        c.execute("UPDATE media SET duration_sec=?, caption_availability=?, height=?, failure_reason=NULL,"
                  " updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?",
                  (info.get("duration"), "available" if has else "none", min(heights) if heights else None, it.media_id))
    _write(fn)


def store_transcript(it: Item, origin: str, segs, *, raw_path: str | None, engine: str,
                     engine_version_: str, model: str | None, compute: str | None, lang: str = "en") -> int:
    def fn(c):
        c.execute("UPDATE transcripts SET status='superseded' WHERE media_id=? AND origin=?", (it.media_id, origin))
        tid = c.execute(
            "INSERT INTO transcripts (media_id, origin, language, engine, engine_version, model, compute_type, raw_path)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (it.media_id, origin, lang, engine, engine_version_, model, compute, raw_path)).lastrowid
        c.executemany("INSERT INTO transcript_segments (transcript_id, seq, start_sec, end_sec, text) VALUES (?,?,?,?,?)",
                      [(tid, n, a, b, t) for n, (a, b, t) in enumerate(segs)])
        if origin == "asr":
            c.execute("INSERT INTO download_attempts (media_id, engine, engine_version, outcome) VALUES (?,?,?,?)",
                      (it.media_id, "yt-dlp", engine_version(), "success"))
        return tid
    return _write(fn)


def record_failure(it: Item, reason: str) -> None:
    _write(lambda c: c.execute(
        "UPDATE media SET failure_reason=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?", (reason, it.media_id)))


# --- network steps -----------------------------------------------------------

def ytdlp(args: list[str], it: Item, jar: Path | None, timeout: int = 900):
    cmd = [_binary(), "--no-playlist", "--no-warnings", *args]
    if it.subscriber and jar:
        cmd += ["--cookies", str(jar)]
    p = subprocess.run(cmd + [it.url], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p, (classify_error(p.stderr)[0] if p.returncode else None)


def do_probe(it: Item, jar):
    p, err = ytdlp(["-J", "--skip-download"], it, jar, 180)
    if err:
        print("   ", scrub(p.stderr)[-160:], file=sys.stderr)
        if "No video could be found" in p.stderr:        # text/image post, not a video: settle it
            record_probe(it, {"formats": [], "duration": None}, None)
            it.duration = 0.0
            return None
        record_probe(it, None, err)
        return err
    info = json.loads(p.stdout)
    record_probe(it, info, None)
    it.duration = info.get("duration")
    subs = list((info.get("subtitles") or {})) + list((info.get("automatic_captions") or {}))
    it.captions = "available" if any(k.startswith("en") for k in subs) else "none"
    if not (info.get("formats") or info.get("duration")):
        it.duration = 0.0          # non-video post
    return None


def do_captions(it: Item, jar):
    stem = CAP_DIR / f"{it.platform}_{it.pid}"
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    for old in CAP_DIR.glob(stem.name + ".*"):
        old.unlink()
    p, err = ytdlp(["--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "en.*,en",
                    "--sub-format", "vtt", "-o", str(stem)], it, jar, 180)
    if err:
        return err
    files = sorted(CAP_DIR.glob(stem.name + ".*.vtt"))
    pick = ([f for f in files if "auto" not in f.name] or files or [None])[0]
    if not pick:
        return "caption_missing"
    segs = parse_vtt(pick.read_text(encoding="utf-8", errors="replace"))
    if not segs:
        return "caption_empty"
    store_transcript(it, "caption", segs, raw_path=str(pick.relative_to(ROOT / "archive")), engine="yt-dlp",
                     engine_version_=engine_version(), model="auto" if "auto" in pick.name else "manual", compute=None)
    return None


def cleanup_partials() -> int:
    """Startup cleanup: delete leftovers in archive/partials that no live worker owns.

    A worker holds an flock on <stem>.lock while it works on an item, so a file is
    stale exactly when its lock can be taken (crashed/killed worker)."""
    import fcntl
    PART_DIR.mkdir(parents=True, exist_ok=True)
    removed = 0
    for f in sorted(PART_DIR.iterdir()):
        if f.name == ".gitkeep" or f.suffix == ".lock":
            continue
        lock = PART_DIR / (f.name.split(".")[0] + ".lock")
        with open(lock, "a+b") as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                continue                             # live worker owns it
            f.unlink(missing_ok=True)
            removed += 1
    for lock in PART_DIR.glob("*.lock"):             # orphaned lock files
        if not any(x.name.split(".")[0] == lock.stem for x in PART_DIR.iterdir() if x.suffix != ".lock"):
            try:
                with open(lock, "a+b") as fh:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    lock.unlink()
            except OSError:
                pass
    return removed


def do_asr(it: Item, jar, model: str, compute: str):
    import fcntl
    guards.check_admission(PART_DIR)
    PART_DIR.mkdir(parents=True, exist_ok=True)
    stem = PART_DIR / f"{it.platform}_{it.pid}"
    with open(f"{stem}.lock", "a+b") as owner:          # mark this item as owned while we work
        fcntl.flock(owner.fileno(), fcntl.LOCK_EX)
        return _asr_locked(it, jar, model, compute, stem)


def _asr_locked(it: Item, jar, model: str, compute: str, stem: Path):
    p, err = ytdlp(["-f", ASR_FORMAT, "-N", str(ASR["fragments"]), "-o", f"{stem}.%(ext)s"], it, jar, 3600)
    media = next((f for f in sorted(PART_DIR.glob(stem.name + ".*"))
                  if f.suffix not in (".lock", ".part", ".ytdl")), None)
    if err or not media:
        return err or "download_failed"
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
                                   capture_output=True, text=True).stdout.strip())
        segs, info, engine, asr_version, used_model, used_compute = None, None, None, None, model, compute
        if ASR["mode"] == "cloud":
            try:
                import cloud_asr
                segs, info, wall, cost = cloud_asr.transcribe_cloud(str(media), ASR["cloud_model"], ASR["parallel"])
                engine, asr_version, used_model, used_compute = "openrouter", "audio/transcriptions", ASR["cloud_model"], None
                print(f"    cloud asr: {dur/60:.0f} min in {wall:.0f}s, ${cost:.4f}", flush=True)
            except cloud_asr.CloudASRError as e:      # includes missing key; fall back to local GPU
                print(f"    cloud asr failed ({str(e)[:120]}); falling back to local Whisper", file=sys.stderr, flush=True)
                segs = None
        if segs is None:
            (segs, info, _), asr_version = gpu_transcribe(str(media), model, compute)
            engine = "faster-whisper"
        if not segs:
            return "asr_no_speech"
        if abs(segs[-1][1] - dur) > max(0.1 * dur, 120) and segs[-1][1] < 0.8 * dur:
            print(f"    warn: transcript ends {segs[-1][1]:.0f}s of {dur:.0f}s", file=sys.stderr)
        store_transcript(it, "asr", segs, raw_path=None, engine=engine,
                         engine_version_=asr_version, model=used_model, compute=used_compute, lang=info.language)
        return None
    finally:
        media.unlink(missing_ok=True)            # transcripts only: do not keep media


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", help="restrict to platform/media_id rows in this CSV (pilot); exempt from Gate B")
    ap.add_argument("--min-duration", type=float, default=MIN_DURATION)
    ap.add_argument("--platform", choices=["x", "rumble"])
    ap.add_argument("--subscriber-only", action="store_true")
    ap.add_argument("--public-only", action="store_true", help="non-subscriber items only (anonymous requests, no cookies)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--shard", help="i/N: this worker takes media_id %% N == i (parallel workers)")
    ap.add_argument("--asr", choices=["cloud", "local"], default="local",
                    help="local = faster-whisper on the GPU (default); cloud = OpenRouter Whisper (opt-in only)")
    ap.add_argument("--cloud-model", default=ASR["cloud_model"])
    ap.add_argument("--cloud-parallel", type=int, default=ASR["parallel"])
    ap.add_argument("--fragments", type=int, default=ASR["fragments"],
                    help="concurrent HLS fragments per download (X serves ~21 KB/s per sequential stream)")
    ap.add_argument("--model", default="medium")
    ap.add_argument("--compute", default="int8_float16")
    ap.add_argument("--dry-run", action="store_true", help="offline: print the plan only")
    a = ap.parse_args()

    ASR.update(mode=a.asr, cloud_model=a.cloud_model, parallel=a.cloud_parallel, fragments=a.fragments)
    conn = connect(DB)
    items = load_items(conn, a.manifest)
    conn.close()
    if a.platform:
        items = [i for i in items if i.platform == a.platform]
    if a.subscriber_only:
        items = [i for i in items if i.subscriber]
    if a.public_only:
        items = [i for i in items if not i.subscriber]
    if a.shard:
        i, n = map(int, a.shard.split("/"))
        items = [it for it in items if it.media_id % n == i]
    if a.limit:
        items = items[: a.limit]
    print(plan_summary(items))
    if a.dry_run:
        return 0
    if not a.manifest:
        guards.require_gate_b()
    print(f"startup cleanup: removed {cleanup_partials()} stale partial file(s)", flush=True)

    tmp = Path(tempfile.mkdtemp(prefix="jar_"))
    jar = None
    if JAR.exists():
        jar = tmp / "jar.txt"
        shutil.copy(JAR, jar)
        jar.chmod(0o600)
    blocks, done = 0, Counter()
    try:
        for n, it in enumerate(items, 1):
            if decide(it, a.min_duration) == "probe":
                err = do_probe(it, jar)
                time.sleep(random.uniform(3, 6))
                if err:
                    done[f"probe_{err}"] += 1
                    blocks = blocks + 1 if err in BLOCK_CLASSES else 0
                    if blocks >= STOP_AFTER_BLOCKS:
                        print("STOP: repeated rate-limit/login signals; operator boundary, not bypassing")
                        break
                    continue
                blocks = 0
            action = decide(it, a.min_duration)
            if action == "probe":                       # probed OK but no duration (GIF / odd media): never ASR it
                record_failure(it, "no_duration")
                done["no_duration"] += 1
                continue
            tag = f"[{n}/{len(items)}] {it.platform}{'*' if it.subscriber else ''} {it.pid} ({(it.duration or 0)/60:.0f} min)"
            if it.duration == 0.0:
                done["no_video"] += 1
                continue
            if action == "skip_short":
                done["skipped_short"] += 1
                continue
            try:
                err = do_captions(it, jar) if action == "captions" else do_asr(it, jar, a.model, a.compute)
                if err and action == "captions":                   # caption listed but unusable -> Whisper fallback
                    err = do_asr(it, jar, a.model, a.compute)
                    action = "asr"
            except guards.DownloadBlocked as e:
                print("STOP:", e)
                break
            except Exception as e:                      # one bad item must not kill the worker
                err = f"exception_{type(e).__name__}"
                print(f"    {tag}: {type(e).__name__}: {str(e)[:150]}", file=sys.stderr, flush=True)
            if err:
                record_failure(it, err)
                done[f"failed_{err}"] += 1
                blocks = blocks + 1 if err in BLOCK_CLASSES else 0
                if blocks >= STOP_AFTER_BLOCKS:
                    print("STOP: repeated rate-limit/login signals; operator boundary, not bypassing")
                    break
            else:
                done[action] += 1
                blocks = 0
            print(tag, action, err or "ok", flush=True)
            time.sleep(random.uniform(3, 6))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("summary:", dict(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
