"""Knowledge-graph extraction worker for ONE provider (run one process per provider).

  kg_extract.py --provider openai [--threads 8] [--model gpt-4.1-mini] [--max-usd 8]
  kg_extract.py --provider kimi   [--threads 4]
  --pilot-ids 1,2,3   run exactly these chunks for this provider (cross-provider comparison)

Providers share one queue: a chunk is claimed (kg_extractions row) by exactly one provider in
normal mode. openai = chat-completions API with OPENAI_API_KEY; kimi = the `kimi` CLI on the
operator's Kimi Code login (no OpenRouter, no Claude). Prompt: prompts/kg_extract.md.
Finishes with a `summary:` line (the supervisor relies on it).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from kg_lib import build_prompt, extract_json, validate  # noqa: E402
from src.archive import db  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
PRICE = {"gpt-4.1-mini": (0.40, 1.60), "gpt-4.1": (2.00, 8.00), "gpt-4o-mini": (0.15, 0.60)}  # USD / M tokens (list price)
STALE_CLAIM_MIN = 20
STOP_AFTER_FAILURES = 12      # consecutive failures -> stop (provider down / quota / auth)
BATCH = 8

lock = threading.Lock()
state = {"ok": 0, "failed": 0, "consec_fail": 0, "usd": 0.0, "stop": False, "t0": time.monotonic()}


def claim(provider: str, n: int, pilot_ids: list[int] | None):
    def fn(c):
        c.execute("DELETE FROM kg_extractions WHERE status='claimed' AND claimed_at < strftime('%Y-%m-%dT%H:%M:%fZ','now', ?)",
                  (f"-{STALE_CLAIM_MIN} minutes",))
        if pilot_ids is not None:
            q = ("SELECT k.id FROM kg_chunks k WHERE k.id IN (%s) AND NOT EXISTS "
                 "(SELECT 1 FROM kg_extractions e WHERE e.chunk_id=k.id AND e.provider=?) LIMIT ?"
                 % ",".join("?" * len(pilot_ids)))
            ids = [r[0] for r in c.execute(q, (*pilot_ids, provider, n))]
        else:
            ids = [r[0] for r in c.execute(
                "SELECT k.id FROM kg_chunks k WHERE NOT EXISTS (SELECT 1 FROM kg_extractions e WHERE e.chunk_id=k.id)"
                " ORDER BY k.id LIMIT ?", (n,))]
        c.executemany("INSERT INTO kg_extractions (chunk_id, provider, status) VALUES (?,?, 'claimed')",
                      [(i, provider) for i in ids])
        rows = []
        for i in ids:
            r = c.execute("SELECT k.id, k.text, k.start_sec, k.end_sec, p.text, m.platform, m.platform_media_id"
                          " FROM kg_chunks k JOIN media m ON m.id=k.media_id LEFT JOIN posts p ON p.id=m.post_id"
                          " WHERE k.id=?", (i,)).fetchone()
            rows.append(r)
        return rows
    return db.write(DB, fn)


def finish(chunk_id, provider, model, status, **kw):
    def fn(c):
        c.execute("UPDATE kg_extractions SET model=?, status=?, finished_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),"
                  " latency_sec=?, input_tokens=?, output_tokens=?, cost_usd=?, rel_dropped=?, error=?, result_json=?"
                  " WHERE chunk_id=? AND provider=?",
                  (model, status, kw.get("latency"), kw.get("tin"), kw.get("tout"), kw.get("usd"),
                   kw.get("dropped", 0), kw.get("error"), kw.get("result"), chunk_id, provider))
    db.write(DB, fn)


def call_openai(prompt: str, model: str):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY not set")
    body = json.dumps({"model": model, "temperature": 0, "response_format": {"type": "json_object"},
                       "messages": [{"role": "system", "content": "You output only valid JSON."},
                                    {"role": "user", "content": prompt}]}).encode()
    last = ""
    for attempt in range(6):
        req = urllib.request.Request(OPENAI_URL, data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.loads(r.read())
            u = d.get("usage", {})
            return d["choices"][0]["message"]["content"], u.get("prompt_tokens"), u.get("completion_tokens")
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} {e.read()[:160]!r}"
            if e.code not in (408, 409, 429, 500, 502, 503, 504):
                raise RuntimeError(last) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = type(e).__name__
        time.sleep(min(60, 2 ** attempt) + random.uniform(0, 1.5))
    raise RuntimeError(f"gave up after retries ({last})")


def call_kimi(prompt: str, _model: str):
    env = dict(os.environ)
    with tempfile.TemporaryDirectory(prefix="kimi_kg_") as d:       # empty cwd: nothing for the agent to touch
        p = subprocess.run(["kimi1", prompt + "\n\nReturn ONLY the JSON object. Do not use any tools or read any files."],
                           capture_output=True, text=True, timeout=420, cwd=d, env=env, errors="replace")
    if p.returncode != 0 and not p.stdout.strip():
        raise RuntimeError(f"kimi rc={p.returncode}: {p.stderr[-160:]}")
    return p.stdout, None, None


def work(provider: str, model: str, row, max_usd: float | None):
    cid, text, s, e, post_text, plat, pid = row
    source = (post_text or f"{plat} {pid}")[:120].replace("\n", " ")
    prompt = build_prompt(text, source, s, e)
    t0 = time.monotonic()
    try:
        raw, tin, tout = (call_openai if provider == "openai" else call_kimi)(prompt, model)
        obj = extract_json(raw)
        if obj is None:
            raise ValueError("no JSON object with 'entities' in response")
        clean, dropped = validate(obj)
        usd = None
        if provider == "openai" and tin is not None:
            pin, pout = PRICE.get(model, (0, 0))
            usd = (tin * pin + (tout or 0) * pout) / 1e6
        finish(cid, provider, model, "ok", latency=time.monotonic() - t0, tin=tin, tout=tout, usd=usd,
               dropped=dropped, result=json.dumps(clean, ensure_ascii=False))
        with lock:
            state["ok"] += 1
            state["consec_fail"] = 0
            state["usd"] += usd or 0
            if max_usd is not None and state["usd"] >= max_usd:
                state["stop"] = True
    except Exception as ex:
        finish(cid, provider, model, "failed", latency=time.monotonic() - t0, error=f"{type(ex).__name__}: {ex}"[:300])
        with lock:
            state["failed"] += 1
            state["consec_fail"] += 1
            if state["consec_fail"] >= STOP_AFTER_FAILURES:
                state["stop"] = True
                print(f"STOP: {STOP_AFTER_FAILURES} consecutive failures; last: {type(ex).__name__}: {str(ex)[:140]}", flush=True)


def loop(provider, model, pilot_ids, max_usd, limit):
    taken = 0
    while not state["stop"]:
        n = BATCH if limit is None else min(BATCH, limit - taken)
        if n <= 0:
            return
        rows = claim(provider, n, pilot_ids)
        if not rows:
            return
        taken += len(rows)
        for r in rows:
            if state["stop"]:
                finish(r[0], provider, model, "failed", error="skipped: worker stopping")
                continue
            work(provider, model, r, max_usd)
            with lock:
                done = state["ok"] + state["failed"]
            if done % 25 == 0:
                print(f"[{provider}] ok={state['ok']} failed={state['failed']} usd=${state['usd']:.3f} "
                      f"{(time.monotonic()-state['t0'])/60:.1f} min", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["openai", "kimi"], required=True)
    ap.add_argument("--model")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--max-usd", type=float, help="stop after this much metered spend (openai)")
    ap.add_argument("--pilot-ids", help="comma-separated chunk ids to run for this provider")
    ap.add_argument("--limit", type=int, help="max chunks this process takes (split across threads)")
    a = ap.parse_args()
    model = a.model or ("gpt-4.1-mini" if a.provider == "openai" else "kimi-code-default")
    threads = a.threads or (8 if a.provider == "openai" else 4)
    pilot = [int(x) for x in a.pilot_ids.split(",")] if a.pilot_ids else None
    db.init_db(DB)
    per = None if a.limit is None else -(-a.limit // threads)
    with ThreadPoolExecutor(max_workers=threads) as ex:
        list(ex.map(lambda _: loop(a.provider, model, pilot, a.max_usd, per), range(threads)))
    print(f"summary: provider={a.provider} model={model} ok={state['ok']} failed={state['failed']} usd=${state['usd']:.3f} "
          f"minutes={(time.monotonic()-state['t0'])/60:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
