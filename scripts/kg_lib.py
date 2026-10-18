"""Shared pieces for knowledge-graph extraction: chunking, prompt, JSON parsing, validation."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / "prompts" / "kg_extract.md"
PLACEHOLDER = "[PASTE CHUNK HERE]"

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
