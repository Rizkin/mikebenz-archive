"""Cloud ASR via OpenRouter /audio/transcriptions (whisper-large-v3-turbo by default).

Audio is split into CHUNK_SEC mp3 pieces (mono 16 kHz 32 kbps ~ 1.2 MB / 5 min), uploaded
in parallel with retries, and segments are re-offset into one timeline. The API has a
60 s upstream timeout and no URL input, hence small uploads. The key is read from
OPENROUTER_API_KEY and never logged. Returns (segments, info, wall_sec, cost_usd).
"""
from __future__ import annotations

import base64
import json
import os
import random
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = "https://openrouter.ai/api/v1/audio/transcriptions"
CHUNK_SEC = 300
DEFAULT_MODEL = "openai/whisper-large-v3-turbo"
RETRY_STATUS = {408, 429, 500, 502, 503, 504}


class CloudASRError(RuntimeError):
    pass


class _Info:
    def __init__(self, language: str, duration: float):
        self.language, self.duration = language, duration


def _duration(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


def _chunk_mp3(path: str, start: float) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(CHUNK_SEC), "-i", path,
                           "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", "-f", "mp3", "-"],
                          capture_output=True, check=True).stdout


def _post(audio: bytes, model: str, key: str, tries: int = 6) -> dict:
    body = json.dumps({"model": model, "language": "en", "response_format": "verbose_json",
                       "input_audio": {"data": base64.b64encode(audio).decode(), "format": "mp3"}}).encode()
    last = ""
    for attempt in range(tries):
        req = urllib.request.Request(URL, data=body, headers={"Authorization": f"Bearer {key}",
                                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in RETRY_STATUS:
                raise CloudASRError(f"{last}: {e.read()[:200]!r}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = type(e).__name__
        time.sleep(min(60, 2 ** attempt) + random.uniform(0, 1.5))
    raise CloudASRError(f"gave up after {tries} tries ({last})")


def transcribe_cloud(path: str, model: str = DEFAULT_MODEL, parallel: int = 3):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise CloudASRError("OPENROUTER_API_KEY not set")
    total = _duration(path)
    starts = [float(s) for s in range(0, int(total) + 1, CHUNK_SEC) if s < total]
    t0 = time.monotonic()

    def one(start: float):
        audio = _chunk_mp3(path, start)
        return start, (_post(audio, model, key) if audio else {"segments": [], "usage": {}})

    with ThreadPoolExecutor(max_workers=parallel) as ex:
        results = list(ex.map(one, starts))
    segs, cost = [], 0.0
    for start, d in sorted(results):
        cost += float((d.get("usage") or {}).get("cost") or 0)
        for s in d.get("segments") or []:
            text = (s.get("text") or "").strip()
            if text:
                segs.append((start + float(s["start"]), start + float(s["end"]), text))
    return segs, _Info("en", total), time.monotonic() - t0, cost
