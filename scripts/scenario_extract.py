"""Scenario ("game files") extraction worker. Runs one pass per cluster per model, plus "continue" calls.

  scenario_extract.py --providers gpt-sol gpt-luna cc-minimax [--limit N] [--cluster-ids 1,2]

Runs against the LiteLLM proxy (http://127.0.0.1:4000) models. Prompt: prompts/scenario_extract.md.
The model answers in YAML and may stop with `CONTINUED: <key>`; we re-ask until every required section
is delivered or MAX_CALLS. Finishes with a `summary:` line.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import textwrap
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from kg_lib import build_scenario_prompt, hms, parse_scenario_yaml  # noqa: E402
from src.archive import db  # noqa: E402
from src.archive import provider_jobs as pj  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
MAX_CALLS = 20
CALL_TIMEOUT = 5400          # a cluster is ~80k tokens in and a long YAML register out
CANDIDATES = "SELECT id FROM scenario_clusters"
# The proxy models used for extraction. cc-sonnet is deliberately excluded: it draws on the same
# pool the operator's own Claude Code session uses, so exhausting it would break the session.
DEFAULT_PROVIDERS = ["gpt-sol", "gpt-luna", "cc-minimax"]


YAML_SUFFIX = (
    "\n\nReturn ONLY the YAML (and Designer Notes at the end). Do not use any tools or read any files."
    "\nYAML syntax rules: use block style (one key per line), never flow mappings {...}. "
    "Double-quote every string value, and put basis tags like [S]/[I]/[D] inside the quoted text or in their own field."
)


def transcripts_for(media_ids: list[int]) -> list[tuple[str, str, str]]:
    conn = db.connect(DB)
    out = []
    for n, mid in enumerate(media_ids, 1):
        plat, pid, posted, ptext = conn.execute(
            "SELECT m.platform, m.platform_media_id, p.posted_at, p.text FROM media m LEFT JOIN posts p ON p.id=m.post_id"
            " WHERE m.id=?", (mid,)).fetchone()
        segs = conn.execute(
            "SELECT s.start_sec, s.text FROM transcript_segments s WHERE s.transcript_id="
            "(SELECT MAX(id) FROM transcripts WHERE media_id=? AND status='active') ORDER BY s.seq", (mid,)).fetchall()
        text = " ".join(f"[{hms(s)}] {t}" if i % 20 == 0 else t for i, (s, t) in enumerate(segs) if t and t.strip())
        header = f"source: {plat} {pid} ({(ptext or '')[:80]!r}) | date: {posted or 'unknown'} | participants: unlabeled"
        out.append((f"T{n}", header, text))
    conn.close()
    return out


def clean_reply(raw: str) -> str:
    """Kimi prints its reasoning as '• ' bullets and indents the answer; keep from the first `meta:` line, dedented."""
    lines = raw.splitlines()
    start = next((i for i, l in enumerate(lines) if l.strip().lstrip("•").strip() == "meta:"), None)
    if start is None:
        return raw.strip()
    first = lines[start].replace("•", " ", 1)
    return textwrap.dedent("\n".join([first] + lines[start + 1:])).strip()


REQUIRED_KEYS = ["meta", "scenario_frame", "named_entities", "relationship_graph", "roster", "stats",
                 "ai_personalities", "relations", "rules", "mechanics", "events", "decisions",
                 "focus_paths", "conflicts", "gaps"]


def delivered_keys(parts: list[str]) -> list[str]:
    """Top-level keys actually present in the text; the model's own meta.extraction_complete is not trusted."""
    body = "\n".join(parts)
    return [k for k in REQUIRED_KEYS if re.search(rf"^{k}:", body, re.M)]


def continuation_prompt(base: str, parts: list[str], have: list[str], marker: str | None) -> str:
    """Each call is stateless, so a continue call must carry the transcripts and what is already done."""
    tail = "\n".join("\n".join(parts).splitlines()[-40:])
    missing = [k for k in REQUIRED_KEYS if k not in have]
    todo = marker or (f"resume at `{missing[0]}`" if missing else "finish `gaps` and the terminal marker")
    return (base + "\n\nCONTINUATION. An earlier reply to this same task already delivered the top-level sections: "
            f"{', '.join(have)}. Do NOT reprint them. Output ONLY what remains ({todo}), as top-level YAML keys at "
            "column 0, in the same ID scheme and continuing after the IDs shown below. If the last delivered section "
            "was cut off mid-way, first finish it from the next record.\n\nEnd of the earlier reply:\n"
            + tail + YAML_SUFFIX)


def run_cluster(call, cid: int, media_ids: list[int], provider: str):
    base = build_scenario_prompt(transcripts_for(media_ids))
    prompt = base + YAML_SUFFIX
    parts, calls = [], 0
    while calls < MAX_CALLS:
        raw = call(prompt, via_file=True)
        calls += 1
        parts.append(clean_reply(raw))
        marker = [l for l in raw.splitlines() if l.strip().startswith("CONTINUED:")]
        have = delivered_keys(parts)
        if marker or len(have) < len(REQUIRED_KEYS):
            prompt = continuation_prompt(base, parts, have, marker[-1].strip() if marker else None)
        else:
            break
    else:
        dump = ROOT / "archive" / "cache" / f"scenario_raw_{provider}_{cid}.txt"
        dump.write_text("\n\n----\n\n".join(parts), encoding="utf-8")
        raise RuntimeError(f"INCOMPLETE after {MAX_CALLS} calls (raw in {dump.name}); sections: {delivered_keys(parts)}")
    body = "\n".join(l for p in parts for l in p.splitlines() if not l.strip().startswith("CONTINUED:"))
    dump = ROOT / "archive" / "cache" / f"scenario_raw_{provider}_{cid}.txt"
    doc, dropped = parse_scenario_yaml(body)
    if not doc.get("named_entities"):
        dump.write_text("\n\n----\n\n".join(parts), encoding="utf-8")
        raise ValueError(f"raw saved to {dump.name}; no usable 'named_entities'")
    # A pass is only 'ok' if every required section is present AND carries a usable payload.
    # Heading presence alone is not enough: a truncated later section still parses as a heading.
    incomplete = []
    for key in REQUIRED_KEYS:
        value = doc.get(key)
        expected = dict if key in ("meta", "scenario_frame") else (dict, list)
        if not isinstance(value, expected):
            incomplete.append(key)
        elif not value and not re.search(rf"^{key}:\s*\n[ \t]+(?:\[\]|\{{\}})\s*$", body, re.M):
            incomplete.append(key)         # empty section that is not an explicit [] or {}
    if incomplete:
        dump.write_text("\n\n----\n\n".join(parts), encoding="utf-8")
        raise ValueError(f"raw saved to {dump.name}; empty or malformed sections: {incomplete}")
    if dropped:
        dump.write_text("\n\n----\n\n".join(parts), encoding="utf-8")
        print(f"cluster {cid}: dropped {dropped} unparseable records (raw in {dump.name})", flush=True)
    return body, {"n_calls": calls, "model": pj.PROVIDERS[provider].model}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--providers", nargs="+", choices=list(pj.PROVIDERS), default=None,
                    help="models to run (default: the proxy models)")
    ap.add_argument("--provider", choices=list(pj.PROVIDERS), default=None,
                    help="single model (alias for --providers with one entry)")
    ap.add_argument("--workers", type=int, default=6, help="shared total in-flight job budget")
    ap.add_argument("--per-provider", type=int, default=2, help="maximum in-flight jobs per model")
    ap.add_argument("--limit", type=int, default=None, help="max clusters per provider")
    ap.add_argument("--cluster-ids")
    ap.add_argument("--retry-failed", action="store_true",
                    help="also let this provider take over clusters the OTHER provider failed (not only safety refusals)")
    ap.add_argument("--blocked", action="store_true", help="list clusters refused by provider safety policy and exit")
    a = ap.parse_args()
    if a.blocked:
        for cid, pv in pj.refused(DB, pj.SCENARIO):
            print(f"cluster {cid} blocked by {pv}")
        return 0
    providers = a.providers or ([a.provider] if a.provider else DEFAULT_PROVIDERS)
    if len(set(providers)) != len(providers):
        ap.error("--providers must not contain duplicates")
    if a.workers < len(providers) or a.per_provider < 1 or (a.limit is not None and a.limit < 1):
        ap.error("workers must cover each provider; per-provider and limit must be positive")
    if not os.environ.get("LITELLM_MASTER_KEY"):
        ap.error("LITELLM_MASTER_KEY is unset")
    ids = [int(x) for x in a.cluster_ids.split(",")] if a.cluster_ids else None
    for _ in range(30):                         # the other worker may hold the writer lock
        try:
            db.init_db(DB)
            break
        except db.WriterLockError:
            time.sleep(2)
    else:
        raise SystemExit("could not acquire the database writer lock")
    cand = CANDIDATES + (" WHERE id IN (%s)" % ",".join(str(i) for i in ids) if ids else "")
    counts = {name: {o: 0 for o in pj.Outcome} for name in providers}
    started = {name: 0 for name in providers}
    lock = threading.Lock()
    stop_all = threading.Event()
    stopped = {name: threading.Event() for name in providers}
    t0 = time.monotonic()

    def loop(name: str) -> None:
        provider = pj.PROVIDERS[name]
        while not stop_all.is_set() and not stopped[name].is_set():
            with lock:
                if a.limit is not None and started[name] >= a.limit:
                    return
                started[name] += 1
            keys = pj.claim(DB, pj.SCENARIO, name, cand, retry_failed=a.retry_failed)
            if not keys:
                return
            cid = keys[0]
            conn = db.connect(DB)
            try:
                media = json.loads(conn.execute("SELECT media_ids FROM scenario_clusters WHERE id=?", (cid,)).fetchone()[0])
            finally:
                conn.close()

            def work(call):
                return run_cluster(call, cid, media, name)

            outcome = pj.run_job(DB, pj.SCENARIO, provider, cid, work, timeout=CALL_TIMEOUT)
            with lock:
                counts[name][outcome] += 1
                failed = counts[name][pj.Outcome.FAILED] + counts[name][pj.Outcome.REFUSED]
                if outcome is pj.Outcome.RELEASED or (failed >= 3 and counts[name][pj.Outcome.OK] == 0):
                    stopped[name].set()
                print(f"{name} cluster {cid}: {outcome.value}", flush=True)
                if outcome is pj.Outcome.RELEASED:
                    print(f"STOP {name}: quota/rate limit/transport error; released for retry", flush=True)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futures = [pool.submit(loop, name) for _ in range(a.per_provider) for name in providers]
        try:
            for future in futures:
                future.result()
        except KeyboardInterrupt:
            stop_all.set()          # let in-flight calls finish and persist their results
            raise
    for name in providers:
        n = counts[name]
        print(f"summary: provider={name} ok={n[pj.Outcome.OK]} failed={n[pj.Outcome.FAILED]} "
              f"refused={n[pj.Outcome.REFUSED]} released={n[pj.Outcome.RELEASED]} "
              f"minutes={(time.monotonic()-t0)/60:.1f}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
