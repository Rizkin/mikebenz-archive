"""Watchdog for one pipeline worker.

  supervise_pipeline.py [--max-quick-failures 3] -- <worker command...>

Runs the worker; if it exits WITHOUT printing its final `summary:` line (crash,
OOM-kill, signal) it is restarted - safe because the pipeline skips items that
already have a transcript. Gives up after N consecutive quick failures
(exit within QUICK_SEC without a summary) to avoid restart loops. Exit 0 = the
worker finished (summary seen); exit 1 = gave up.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time

QUICK_SEC = 120


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-quick-failures", type=int, default=3)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    label = " ".join(cmd[-3:])
    quick, run = 0, 0
    while True:
        run += 1
        t0, finished = time.monotonic(), False
        print(f"[supervisor] start #{run}: {label}", flush=True)
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for line in p.stdout:
            if line.startswith("summary:"):
                finished = True
            print(line, end="", flush=True)
        rc = p.wait()
        if finished:
            print(f"[supervisor] worker finished (rc={rc}); done", flush=True)
            return 0
        quick = quick + 1 if time.monotonic() - t0 < QUICK_SEC else 0
        print(f"[supervisor] WORKER DIED rc={rc} after {time.monotonic()-t0:.0f}s without summary "
              f"(quick failures {quick}/{a.max_quick_failures})", flush=True)
        if quick >= a.max_quick_failures:
            print("[supervisor] GIVING UP: repeated quick failures", flush=True)
            return 1
        time.sleep(10)


if __name__ == "__main__":
    sys.exit(main())
