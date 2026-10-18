"""Transcript step 3: faster-whisper ASR for items without platform captions.

  transcribe.py bench <audio>                 # model x compute_type timing grid
  transcribe.py run --model M --compute C <platform> <media_id> <audio>
                                              # writes transcripts(origin='asr') + segments
Measured numbers only: bench prints real-time factor (audio_sec / wall_sec).
"""
from __future__ import annotations

import argparse
import glob
import os
import site
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# CUDA libs ship as pip wheels (nvidia-cublas/cudnn); expose them to ctranslate2.
_sp = site.getsitepackages()[0]
_libs = ":".join(glob.glob(_sp + "/nvidia/*/lib"))
if _libs and _libs not in os.environ.get("LD_LIBRARY_PATH", ""):
    os.environ["LD_LIBRARY_PATH"] = _libs + ":" + os.environ.get("LD_LIBRARY_PATH", "")
    os.execv(sys.executable, [sys.executable, *sys.argv])  # loader reads it at start

from faster_whisper import WhisperModel  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
MODEL_DIR = ROOT / "archive" / "models"


CHUNK_SEC = 20 * 60     # bounded memory: 4-6 h videos OOM-killed workers when decoded whole


def decode(path: str, start: float = 0.0, length: float | None = None):
    """ffmpeg -> 16 kHz mono float32 (installed PyAV breaks faster-whisper's own decoder)."""
    import subprocess

    import numpy as np
    cmd = ["ffmpeg", "-v", "error", "-ss", str(start)]
    if length:
        cmd += ["-t", str(length)]
    raw = subprocess.run(cmd + ["-i", path, "-vn", "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def _duration(path: str) -> float:
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


class _Info:
    def __init__(self, language: str, duration: float):
        self.language, self.duration = language, duration


def transcribe(audio: str, model: str, compute: str):
    """Chunked ASR; returns (segments, info, wall_sec). Chunk cuts may clip one boundary word."""
    total = _duration(audio)
    m = WhisperModel(model, device="cuda", compute_type=compute, download_root=str(MODEL_DIR))
    t0 = time.monotonic()
    out, lang, start = [], "en", 0.0
    while start < total:
        samples = decode(audio, start, CHUNK_SEC)
        if samples.size:
            segs, info = m.transcribe(samples, language="en", vad_filter=True, beam_size=1)
            lang = info.language
            out += [(start + s.start, start + s.end, s.text.strip()) for s in segs]
        start += CHUNK_SEC
    return out, _Info(lang, total), time.monotonic() - t0


def bench(audio: str) -> None:
    for model, compute in [("small", "float16"), ("small", "int8_float16"),
                           ("medium", "int8_float16"), ("medium", "int8")]:
        try:
            out, info, wall = transcribe(audio, model, compute)
            print(f"{model:7s} {compute:13s} wall={wall:6.1f}s audio={info.duration:.0f}s "
                  f"RTF={info.duration / wall:5.1f}x segs={len(out)} words={sum(len(t.split()) for *_, t in out)}",
                  flush=True)
        except Exception as e:  # e.g. CUDA OOM on 4 GB
            print(f"{model} {compute}: FAILED {type(e).__name__}: {str(e)[:120]}", flush=True)


def run(platform: str, media_id: str, audio: str, model: str, compute: str) -> None:
    from src.archive.db import WriterLock, connect
    out, info, wall = transcribe(audio, model, compute)
    with WriterLock(DB):
        conn = connect(DB)
        try:
            with conn:
                mid = conn.execute("SELECT id FROM media WHERE platform=? AND platform_media_id=?",
                                   (platform, media_id)).fetchone()[0]
                conn.execute("UPDATE transcripts SET status='superseded' WHERE media_id=? AND origin='asr'", (mid,))
                tid = conn.execute(
                    "INSERT INTO transcripts (media_id, origin, language, engine, engine_version, model, compute_type)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (mid, "asr", info.language, "faster-whisper", _version(), model, compute)).lastrowid
                conn.executemany(
                    "INSERT INTO transcript_segments (transcript_id, seq, start_sec, end_sec, text) VALUES (?,?,?,?,?)",
                    [(tid, n, a, b, t) for n, (a, b, t) in enumerate(out)])
        finally:
            conn.close()
    print(f"{platform}/{media_id}: {len(out)} segments, {info.duration:.0f}s audio in {wall:.1f}s "
          f"(RTF {info.duration / wall:.1f}x)")


def _version() -> str:
    import faster_whisper
    return faster_whisper.__version__


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench"); b.add_argument("audio")
    r = sub.add_parser("run")
    r.add_argument("--model", default="small"); r.add_argument("--compute", default="int8_float16")
    r.add_argument("platform"); r.add_argument("media_id"); r.add_argument("audio")
    a = ap.parse_args()
    bench(a.audio) if a.cmd == "bench" else run(a.platform, a.media_id, a.audio, a.model, a.compute)
