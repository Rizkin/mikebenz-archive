"""Group active transcripts into topic clusters that each fit one model context (scenario_clusters).

Topic = shared Knowledge-graph entities (those seen in >= 2 media items). Greedy: seed with the media
item holding the most shared entities, then keep adding the most-overlapping media item until the
word budget is full. Media with no shared entities are packed by post date. Rebuilds the table.

  scenario_cluster.py [--budget-words 60000]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive import db  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"


def cluster(words: dict[int, int], ents: dict[int, set[int]], dates: dict[int, str], budget: int) -> list[list[int]]:
    left, out = set(words), []
    while left:
        seeded = [m for m in left if ents.get(m)]
        if seeded:
            seed = max(seeded, key=lambda m: (len(ents[m]), -m))
            group, topic, total = [seed], set(ents[seed]), words[seed]
            left.discard(seed)
            while True:
                cand = [(len(topic & ents.get(m, set())), m) for m in left
                        if total + words[m] <= budget and topic & ents.get(m, set())]
                if not cand:
                    break
                _, m = max(cand, key=lambda x: (x[0], -x[1]))
                group.append(m)
                topic |= ents[m]
                total += words[m]
                left.discard(m)
            out.append(group)
        else:                                        # no shared entities: pack by date
            rest = sorted(left, key=lambda m: (dates.get(m) or "", m))
            group, total = [], 0
            for m in rest:
                if group and total + words[m] > budget:
                    break
                group.append(m)
                total += words[m]
                left.discard(m)
            out.append(group)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget-words", type=int, default=60000)
    ap.add_argument("--force", action="store_true", help="rebuild even though finished passes exist (they are deleted)")
    a = ap.parse_args()
    db.init_db(DB)
    conn = db.connect(DB)
    ok = conn.execute("SELECT COUNT(*) FROM scenario_passes WHERE status='ok'").fetchone()[0]
    if ok and not a.force:
        sys.exit(f"{ok} finished scenario passes exist; re-clustering deletes them. Use --force.")
    words = {m: w for m, w in conn.execute(
        "SELECT t.media_id, SUM(length(s.text) - length(replace(s.text,' ','')) + 1) FROM transcripts t"
        " JOIN transcript_segments s ON s.transcript_id=t.id WHERE t.status='active' GROUP BY t.media_id")}
    dates = {m: d for m, d in conn.execute(
        "SELECT m.id, p.posted_at FROM media m LEFT JOIN posts p ON p.id=m.post_id")}
    ents: dict[int, set[int]] = defaultdict(set)
    for m, e in conn.execute(
            "SELECT k.media_id, em.entity_id FROM kg_entity_mentions em JOIN kg_chunks k ON k.id=em.chunk_id"
            " WHERE em.entity_id IN (SELECT id FROM kg_entities WHERE n_videos >= 2)"):
        ents[m].add(e)
    words = {m: w for m, w in words.items() if w}
    groups = cluster(words, ents, dates, a.budget_words)
    rows = [(f"cluster-{n + 1}", sum(words[m] for m in g), json.dumps(g)) for n, g in enumerate(groups)]

    def fn(c):
        c.execute("DELETE FROM scenario_passes WHERE cluster_id IN (SELECT id FROM scenario_clusters)")
        c.execute("DELETE FROM scenario_clusters")
        c.executemany("INSERT INTO scenario_clusters (label, n_words, media_ids) VALUES (?,?,?)", rows)
    db.write(DB, fn)
    print(f"{len(words)} transcribed media items -> {len(rows)} clusters "
          f"(words per cluster: min {min((r[1] for r in rows), default=0)}, max {max((r[1] for r in rows), default=0)})")


if __name__ == "__main__":
    main()
