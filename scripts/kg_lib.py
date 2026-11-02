"""Shared pieces for knowledge-graph extraction: chunking, prompt, JSON parsing, validation."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / "prompts" / "kg_extract.md"
PLACEHOLDER = "[PASTE CHUNK HERE]"
SCENARIO_PROMPT_PATH = ROOT / "prompts" / "scenario_extract.md"
SCENARIO_PLACEHOLDER = "[PASTE TRANSCRIPTS HERE]"

TARGET_WORDS = 1400        # ~1.9k tokens
OVERLAP_WORDS = 150        # context carried between neighbouring chunks
MARK_EVERY_SEC = 120       # inline [hh:mm:ss] markers so temporal context survives
REL_KEYS = ("source", "target", "type")


def hms(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def chunk_segments(segs: list[tuple[float, float, str]]) -> list[dict]:
    """segs: [(start, end, text)] -> overlapping word-window chunks on segment boundaries."""
    chunks, i, n = [], 0, len(segs)
    wc = [len(t.split()) for _, _, t in segs]
    while i < n:
        j, words = i, 0
        while j < n and (words < TARGET_WORDS or j == i):
            words += wc[j]
            j += 1
        parts, last_mark = [], -1e9
        for k in range(i, j):
            st, _, tx = segs[k]
            if st - last_mark >= MARK_EVERY_SEC or k == i:
                parts.append(f"[{hms(st)}]")
                last_mark = st
            parts.append(tx)
        chunks.append({"start_sec": segs[i][0], "end_sec": segs[j - 1][1],
                       "n_words": words, "text": " ".join(parts)})
        if j >= n:
            break
        back, k = 0, j
        while k > i + 1 and back < OVERLAP_WORDS:     # next chunk starts OVERLAP_WORDS earlier
            k -= 1
            back += wc[k]
        i = max(k, i + 1)
    return chunks


def build_prompt(chunk_text: str, source: str, start_sec: float, end_sec: float) -> str:
    body = f"[Source: {source}; segment {hms(start_sec)}-{hms(end_sec)}]\n{chunk_text}"
    return PROMPT_PATH.read_text(encoding="utf-8").replace(PLACEHOLDER, body)


def build_scenario_prompt(transcripts: list[tuple[str, str, str]]) -> str:
    """transcripts: [(label 'T1', 'source | date | speakers' header, full text)] in prompt order."""
    body = "\n\n".join(f"=== {tid}: {header} ===\n{text}" for tid, header, text in transcripts)
    return SCENARIO_PROMPT_PATH.read_text(encoding="utf-8").replace(SCENARIO_PLACEHOLDER, body)


def extract_json(text: str) -> dict | None:
    """Last JSON object in text that looks like an extraction (tolerates prose / code fences)."""
    dec, best = json.JSONDecoder(), None
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict) and "entities" in obj:
            best = obj
    return best


def validate(obj: dict) -> tuple[dict, int]:
    """Return (clean, dropped_relationships). Raises ValueError if structurally unusable."""
    ents = obj.get("entities")
    rels = obj.get("relationships", [])
    if not isinstance(ents, list) or not isinstance(rels, list):
        raise ValueError("entities/relationships must be lists")
    clean_e, ids = [], set()
    for e in ents:
        if isinstance(e, dict) and e.get("id") and e.get("name"):
            e.setdefault("type", "Other")
            e.setdefault("aliases", [])
            clean_e.append(e)
            ids.add(str(e["id"]))
    clean_r, dropped = [], 0
    for r in rels:
        if (isinstance(r, dict) and all(r.get(k) for k in REL_KEYS)
                and str(r["source"]) in ids and str(r["target"]) in ids):
            clean_r.append(r)
        else:
            dropped += 1
    return {"entities": clean_e, "relationships": clean_r, "summary": str(obj.get("summary", ""))}, dropped


def parse_scenario_yaml(text: str) -> tuple[dict, int]:
    """Parse a scenario reply; a part with bad syntax is retried by sub-key, then record by record.

    Returns (doc, n_dropped_records). Records that cannot be parsed are dropped, never repaired.
    """
    import yaml
    text = re.sub(r"^[^\n]*Designer Notes.*?(?=^[a-z_]+:\s*$|\Z)", "", text, flags=re.M | re.S).strip().removeprefix("```yaml").removesuffix("```").strip()
    dropped = 0
    # continuation replies add chatter and fences between parts; column-0 prose is never YAML in this format
    text = "\n".join(l for l in text.splitlines()
                     if not l.lstrip().startswith("```") and (not l[:1].strip() or re.match(r"[A-Za-z_]+:|#|- ", l)))

    def merge_part(old, new):
        if isinstance(old, dict) and isinstance(new, dict):
            return {**old, **{k: merge_part(old[k], v) if k in old else v for k, v in new.items()}}
        if isinstance(old, list) and isinstance(new, list):
            return old + new
        return new if new is not None else old

    def records(chunk: str) -> list:
        nonlocal dropped
        out = []
        for rec in re.split(r"^(?=\s{0,8}- )", chunk, flags=re.M)[1:]:
            try:
                out.extend(yaml.safe_load("x:\n" + rec)["x"] or [])
            except (yaml.YAMLError, TypeError, KeyError):
                dropped += 1
        return out

    def section(chunk: str):
        try:
            return yaml.safe_load("x:\n" + "\n".join("  " + l for l in chunk.splitlines()))["x"]
        except yaml.YAMLError:
            pass
        subs = re.split(r"^(?=  [A-Za-z_]+:\s*$)", chunk, flags=re.M)
        if len(subs) > 2:
            return {k: v for sub in subs if sub.strip() for k, v in [(sub.split(":", 1)[0].strip(), section_body(sub))]}
        return records(chunk)

    def section_body(sub: str):
        body = sub.split("\n", 1)[1] if "\n" in sub else ""
        try:
            return yaml.safe_load("x:\n" + body)["x"]
        except yaml.YAMLError:
            return records(body)

    doc: dict = {}
    for sec in re.split(r"^(?=[a-z_]+:\s*$)", text, flags=re.M):
        if sec.strip():
            key, body = sec.split(":", 1)[0].strip(), sec.split("\n", 1)[1] if "\n" in sec else ""
            val = section(body) if body.strip() else None
            doc[key] = merge_part(doc[key], val) if key in doc else val       # a section re-sent by a continuation call
    return doc, dropped
