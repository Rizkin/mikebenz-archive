"""Knowledge-graph extraction worker for ONE provider (run one process per provider).

  kg_extract.py --provider kimi [--threads 6]
  kg_extract.py --provider glm  [--threads 4]
  --pilot-ids 1,2,3   run exactly these chunks for this provider (cross-provider comparison)

Providers share one queue: a chunk is claimed (kg_extractions row) by exactly one provider in
normal mode. kimi = the `kimi` CLI on the operator's Kimi Code login; glm = the `glm` wrapper
(Claude Code harness on the operator's Z.ai GLM plan). Subscription CLIs only: no OpenAI, no
OpenRouter, no metered API. Prompt: prompts/kg_extract.md.
Finishes with a `summary:` line (the supervisor relies on it).
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from kg_lib import build_prompt, extract_json, validate  # noqa: E402
from src.archive import db  # noqa: E402
from src.archive import provider_jobs as pj  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
STOP_AFTER_FAILURES = 12      # consecutive failures -> stop (provider down / quota / auth)
TIMEOUT = {"kimi": 420, "glm": 900}
SUFFIX = "\n\nReturn ONLY the JSON object. Do not use any tools or read any files."

lock = threading.Lock()
state = {"ok": 0, "failed": 0, "consec_fail": 0, "stop": False, "t0": time.monotonic()}


def chunk_row(chunk_id: int):
    conn = db.connect(DB)
    try:
        return conn.execute("SELECT k.id, k.text, k.start_sec, k.end_sec, p.text, m.platform, m.platform_media_id"
                            " FROM kg_chunks k JOIN media m ON m.id=k.media_id LEFT JOIN posts p ON p.id=m.post_id"
                            " WHERE k.id=?", (chunk_id,)).fetchone()
    finally:
        conn.close()


def make_work(model: str, row):
    _, text, s, e, post_text, plat, pid = row
    source = (post_text or f"{plat} {pid}")[:120].replace("\n", " ")
    prompt = build_prompt(text, source, s, e)

    def work(call):
        obj = extract_json(call(prompt + SUFFIX))
        if obj is None:
            raise ValueError("no JSON object with 'entities' in response")
        clean, dropped = validate(obj)
        return json.dumps(clean, ensure_ascii=False), {"model": model, "rel_dropped": dropped}
    return work


def loop(provider, model, pilot_ids, limit):
    taken = 0
    cand = "SELECT id FROM kg_chunks"
    if pilot_ids is not None:
        cand += " WHERE id IN (%s)" % ",".join(str(i) for i in pilot_ids)
    while not state["stop"] and (limit is None or taken < limit):
        keys = pj.claim(DB, pj.KG, provider.name, cand, compare=pilot_ids is not None)
        if not keys:
            return
        taken += 1
        outcome = pj.run_job(DB, pj.KG, provider, keys[0], make_work(model, chunk_row(keys[0])), timeout=TIMEOUT[provider.name])
        with lock:
            if outcome is pj.Outcome.OK:
                state["ok"] += 1
                state["consec_fail"] = 0
            else:
                state["failed"] += outcome is not pj.Outcome.RELEASED
                state["consec_fail"] += 1
                if outcome is pj.Outcome.RELEASED or state["consec_fail"] >= STOP_AFTER_FAILURES:
                    state["stop"] = True
                    print(f"STOP: {outcome.value}; {state['consec_fail']} consecutive non-ok", flush=True)
            done = state["ok"] + state["failed"]
        if done and done % 25 == 0:
            print(f"[{provider.name}] ok={state['ok']} failed={state['failed']} "
                  f"{(time.monotonic()-state['t0'])/60:.1f} min", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["kimi", "glm"], required=True)
    ap.add_argument("--model")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--pilot-ids", help="comma-separated chunk ids to run for this provider")
    ap.add_argument("--limit", type=int, help="max chunks this process takes (split across threads)")
    a = ap.parse_args()
    model = a.model or ("kimi-code-default" if a.provider == "kimi" else "glm-default")
    threads = a.threads or (6 if a.provider == "kimi" else 4)
    pilot = [int(x) for x in a.pilot_ids.split(",")] if a.pilot_ids else None
    db.init_db(DB)
    per = None if a.limit is None else -(-a.limit // threads)
    provider = pj.PROVIDERS[a.provider]
    with ThreadPoolExecutor(max_workers=threads) as ex:
        list(ex.map(lambda _: loop(provider, model, pilot, per), range(threads)))
    print(f"summary: provider={a.provider} model={model} ok={state['ok']} failed={state['failed']} "
          f"minutes={(time.monotonic()-state['t0'])/60:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
