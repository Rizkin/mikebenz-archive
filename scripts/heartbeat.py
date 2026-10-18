"""Progress heartbeat: transcript counts per platform every INTERVAL s.

Warns if nothing changed for STALL_SEC. Exits when no pipeline worker is running
(after a final line), so it can run as a tracked background task.
"""
from __future__ import annotations

import sqlite3
import subprocess
import time
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "archive" / "manifest.sqlite3"
INTERVAL, STALL_SEC = 300, 900


def counts() -> dict:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30)
    try:
        rows = c.execute("SELECT m.platform, t.origin, COUNT(*) FROM transcripts t JOIN media m ON m.id=t.media_id"
                         " WHERE t.status='active' GROUP BY 1,2").fetchall()
    finally:
        c.close()
    return {f"{p}/{o}": n for p, o, n in rows}


def workers_alive() -> int:
    out = subprocess.run(["pgrep", "-f", "scripts/transcript_pipe[l]ine.py"], capture_output=True, text=True).stdout
    return len(out.split())


def main() -> None:
    last, last_change = None, time.monotonic()
    while True:
        cur = counts()
        if cur != last:
            last, last_change = cur, time.monotonic()
        stalled = time.monotonic() - last_change
        alive = workers_alive()
        msg = f"[heartbeat {time.strftime('%H:%M:%S')}] workers={alive} transcripts={cur} total={sum(cur.values())}"
        if stalled >= STALL_SEC and alive:
            msg += f"  WARNING: no new transcripts for {stalled/60:.0f} min"
        print(msg, flush=True)
        if not alive:
            print("[heartbeat] no workers running; exiting", flush=True)
            return
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
