"""Keep the knowledge-graph extraction going on Kimi / GLM whenever their quota is available.

Every INTERVAL seconds: if chunks are still missing, probe each provider with a tiny prompt; for
each one that answers, run `kg_extract.py --provider X` (it stops by itself at the quota wall).
Failed rows are re-queued each cycle. Exits (and prints `summary:`) when every chunk has a result.
Probing uses the subscription CLIs only: no OpenAI, no OpenRouter, no metered API.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive import db  # noqa: E402
from src.archive import provider_jobs as pj  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
INTERVAL = 600
# Only the CLI providers can be probed for quota this way; the proxy models are not probed here.
# Claude (sonnet) is a manual fallback only.
PROVIDERS = {name: [p.wrapper] for name, p in pj.PROVIDERS.items()
             if isinstance(p, pj.CliProvider) and name != "sonnet"}
THREADS = {"kimi": "6", "glm": "4"}
PROBE = "Reply with exactly the word: ok. Do not use any tools."


def missing() -> int:
    c = db.connect(DB)
    try:
        return c.execute("SELECT COUNT(*) FROM kg_chunks k WHERE NOT EXISTS "
                         "(SELECT 1 FROM kg_extractions e WHERE e.chunk_id=k.id AND e.status='ok')").fetchone()[0]
    finally:
        c.close()


def requeue() -> None:
    db.write(DB, lambda c: c.execute(
        "DELETE FROM kg_extractions WHERE status IN ('failed','claimed') AND chunk_id NOT IN "
        "(SELECT chunk_id FROM kg_extractions WHERE status='ok')"))


def available(provider: str) -> bool:
    with tempfile.TemporaryDirectory(prefix="probe_") as d:
        try:
            p = subprocess.run([*PROVIDERS[provider], PROBE], capture_output=True, text=True, timeout=180, cwd=d, errors="replace")
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return False
    text = (p.stdout + p.stderr).lower()
    if any(w in text for w in ("usage limit", "purchase extra usage", "upgrade your plan", "quota", "unauthorized", "invalid api key", "401", "403")):
        return False
    return p.returncode == 0 and "ok" in text


def stamp() -> str:
    return time.strftime("%H:%M:%S")


def main() -> int:
    t0 = time.monotonic()
    while True:
        left = missing()
        if left == 0:
            print(f"summary: all chunks have a result; {(time.monotonic() - t0) / 3600:.1f} h", flush=True)
            return 0
        requeue()
        up = [p for p in PROVIDERS if available(p)]
        print(f"[{stamp()}] {left} chunks missing; available now: {up or 'none'}", flush=True)
        procs = [subprocess.Popen([sys.executable, "-u", str(ROOT / "scripts" / "kg_extract.py"), "--provider", p,
                                   "--threads", THREADS[p]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                 for p in up]
        for pr in procs:
            out = pr.communicate()[0] or ""
            tail = [l for l in out.splitlines() if l.startswith("summary:")]
            print(f"[{stamp()}] {tail[-1] if tail else 'worker ended'}", flush=True)
        print(f"[{stamp()}] now {missing()} missing; next check in {INTERVAL // 60} min", flush=True)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    sys.exit(main())
