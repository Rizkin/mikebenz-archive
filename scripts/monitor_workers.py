"""Worker monitor: one stdout line per event (designed for the Monitor tool).

Watches the live supervisor processes (scripts/supervise_pipeline.py) and reports:
  STOPPED   a supervisor vanished; says FINISHED (nothing left) or UNRESOLVED (work/failures remain)
  STALL     no new transcripts for STALL_SEC while workers are alive
  PROGRESS  periodic counts
  ALL DONE  every monitored supervisor is gone (monitor exits)
Scopes are parsed from the supervisors' command lines at startup.
"""
from __future__ import annotations

import re
import subprocess
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import transcript_pipeline as tp  # noqa: E402
from src.archive.db import connect  # noqa: E402

POLL, PROGRESS_SEC, STALL_SEC = 30, 900, 1200


def supervisors() -> dict[int, str]:
    out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True).stdout
    res = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\d+) \S*python\S* -u scripts/supervise_pipeline\.py -- .*transcript_pipeline\.py (.*)$", line)
        if m:
            res[int(m.group(1))] = m.group(2).strip()
    return res


def remaining(scope: str) -> tuple[int, Counter]:
    """Items this scope's worker would still act on (excludes known-short / non-video)."""
    toks = scope.split()
    plat = toks[toks.index("--platform") + 1] if "--platform" in toks else None
    conn = connect(tp.DB)
    try:
        items = tp.load_items(conn, None)
    finally:
        conn.close()
    if plat:
        items = [i for i in items if i.platform == plat]
    if "--subscriber-only" in toks:
        items = [i for i in items if i.subscriber]
    if "--public-only" in toks:
        items = [i for i in items if not i.subscriber]
    if "--shard" in toks:
        i, n = map(int, toks[toks.index("--shard") + 1].split("/"))
        items = [it for it in items if it.media_id % n == i]
    todo = [it for it in items if tp.decide(it) != "skip_short"]
    return len(todo), Counter(tp.decide(it) for it in todo)


def counts() -> dict:
    c = sqlite3.connect(f"file:{tp.DB}?mode=ro", uri=True, timeout=30)
    try:
        return {f"{p}/{o}": n for p, o, n in c.execute(
            "SELECT m.platform, t.origin, COUNT(*) FROM transcripts t JOIN media m ON m.id=t.media_id"
            " WHERE t.status='active' GROUP BY 1,2")}
    finally:
        c.close()


def say(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main() -> None:
    watch = supervisors()
    if not watch:
        say("no supervisors running - nothing to monitor")
        return
    say(f"monitoring {len(watch)} supervisors: " + "; ".join(sorted(watch.values())))
    last_counts, last_change, last_progress, stalled_said = counts(), time.monotonic(), time.monotonic(), False
    while watch:
        time.sleep(POLL)
        alive = supervisors()
        for pid in [p for p in watch if p not in alive]:
            scope = watch.pop(pid)
            try:
                n, kinds = remaining(scope)
            except Exception as e:                      # DB busy etc.; still report the death
                n, kinds = -1, Counter({"count_error": str(e)[:60]})
            if n == 0:
                say(f"STOPPED FINISHED  [{scope}] nothing left to do")
            else:
                say(f"STOPPED UNRESOLVED [{scope}] {n} items left {dict(kinds)} - investigate/relaunch")
        cur = counts()
        if cur != last_counts:
            last_counts, last_change, stalled_said = cur, time.monotonic(), False
        if watch and not stalled_said and time.monotonic() - last_change > STALL_SEC:
            say(f"STALL no new transcripts for {STALL_SEC//60} min, {len(watch)} workers alive: {cur}")
            stalled_said = True
        if watch and time.monotonic() - last_progress > PROGRESS_SEC:
            last_progress = time.monotonic()
            say(f"PROGRESS workers={len(watch)} total={sum(cur.values())} {cur}")
    say(f"ALL DONE final transcripts total={sum(counts().values())} {counts()}")


if __name__ == "__main__":
    main()
