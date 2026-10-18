"""Build kg_chunks from the active transcripts (one transcript per media: the newest).

Idempotent: transcripts that already have chunks are skipped. Run:  kg_chunk.py [--limit-media N]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from kg_lib import chunk_segments  # noqa: E402
from src.archive import db  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-media", type=int)
    a = ap.parse_args()
    conn = db.connect(DB)
    conn.close()
    db.init_db(DB)                                  # applies 0002 if needed
    conn = db.connect(DB)
    tids = [r[0] for r in conn.execute(
        "SELECT MAX(t.id) FROM transcripts t WHERE t.status='active' GROUP BY t.media_id ORDER BY 1")]
    done = {r[0] for r in conn.execute("SELECT DISTINCT transcript_id FROM kg_chunks")}
    todo = [t for t in tids if t not in done][: a.limit_media]
    print(f"{len(tids)} transcripts, {len(done)} already chunked, chunking {len(todo)}")
    total = 0
    for tid in todo:
        media_id = conn.execute("SELECT media_id FROM transcripts WHERE id=?", (tid,)).fetchone()[0]
        segs = [(s, e, t) for s, e, t in conn.execute(
            "SELECT start_sec, end_sec, text FROM transcript_segments WHERE transcript_id=? ORDER BY seq", (tid,))
            if t and t.strip()]
        if not segs:
            continue
        chunks = chunk_segments(segs)
        db.write(DB, lambda c: c.executemany(
            "INSERT OR IGNORE INTO kg_chunks (transcript_id, media_id, seq, start_sec, end_sec, n_words, text)"
            " VALUES (?,?,?,?,?,?,?)",
            [(tid, media_id, n, ch["start_sec"], ch["end_sec"], ch["n_words"], ch["text"]) for n, ch in enumerate(chunks)]))
        total += len(chunks)
    row = conn.execute("SELECT COUNT(*), SUM(n_words), AVG(n_words) FROM kg_chunks").fetchone()
    print(f"created {total} chunks; table now: {row[0]} chunks, {row[1]} words, avg {row[2]:.0f} words/chunk")


if __name__ == "__main__":
    main()
