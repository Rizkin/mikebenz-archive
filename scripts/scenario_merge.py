"""Conservative merge of per-cluster scenario YAML into one register (derived; rebuilt every run).

Entities merge only on an exact normalized name/alias match (never fuzzy). Relationships dedup on
(subject, relation, object) after entity merging. Anything with the same name but a different type, or
the same triple with a different status, is logged under `conflicts`, never silently resolved.

  scenario_merge.py [--out archive/exports/scenario_register.yaml]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive import db  # noqa: E402
from kg_lib import parse_scenario_yaml  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
ENTITY_GROUPS = ("countries", "organisations", "people", "other")
ID_TYPE = {"countries": "CTY", "organisations": "ORG", "people": "PER", "other": "OTH"}
SECTIONS = ("roster", "stats", "ai_personalities", "relations", "rules", "mechanics", "events", "decisions", "focus_paths")


def norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def load_clusters() -> list[tuple[int, list[int], dict]]:
    conn = db.connect(DB)
    out = []
    for cid, media, text in conn.execute(
            "SELECT p.cluster_id, k.media_ids, p.result_yaml FROM scenario_passes p"
            " JOIN scenario_clusters k ON k.id=p.cluster_id WHERE p.status='ok' ORDER BY p.cluster_id"):
        out.append((cid, json.loads(media), parse_scenario_yaml(text)[0]))
    conn.close()
    return out


def merge(clusters) -> dict:
    ents: dict[str, dict] = {}                 # canonical key -> record
    by_name: dict[str, str] = {}               # normalized name/alias -> canonical key
    remap: dict[tuple[int, str], str] = {}     # (cluster, local id) -> merged id
    conflicts, rels = [], {}
    for cid, media, doc in clusters:
        tmap = {f"T{i}": m for i, m in enumerate(media, 1)}
        groups = doc.get("named_entities") or {}
        for g in ENTITY_GROUPS:
            for e in groups.get(g) or []:
                if not isinstance(e, dict) or not e.get("name"):
                    continue
                names = {norm(e["name"])} | {norm(a) for a in e.get("aliases") or []}
                hit = next((by_name[n] for n in names if n in by_name), None)
                media_ids = sorted({tmap[t] for t in e.get("transcripts") or e.get("source_transcripts") or [] if t in tmap}
                                   or set(media))
                if hit is None:
                    base = f"ENT-{ID_TYPE[g]}-{norm(e['name']).replace(' ', '-')}"
                    key, n = base, 1
                    while key in ents:                       # global id is minted here, never taken from a cluster
                        n += 1
                        key = f"{base}-{n}"
                    ents[key] = {**e, "id": key, "group": g, "media_ids": media_ids, "clusters": [cid], "source_ids": []}
                    hit = key
                else:
                    cur = ents[hit]
                    if norm(cur.get("type")) != norm(e.get("type")) and e.get("type") and cur.get("type"):
                        conflicts.append({"kind": "entity_type", "entity": cur["id"], "versions": [cur["type"], e["type"]], "cluster": cid})
                    cur["aliases"] = sorted(set(cur.get("aliases") or []) | set(e.get("aliases") or []) | {e["name"]} - {cur["name"]})
                    cur["media_ids"] = sorted(set(cur["media_ids"]) | set(media_ids))
                    cur["clusters"] = sorted(set(cur["clusters"]) | {cid})
                    cur["accuracy"] = max(cur.get("accuracy") or 0, e.get("accuracy") or 0) or None
                for n in names:
                    by_name.setdefault(n, hit)
                if e.get("id"):
                    if (cid, e["id"]) in remap and remap[(cid, e["id"])] != hit:
                        conflicts.append({"kind": "local_id_reused", "cluster": cid, "local_id": e["id"],
                                          "entities": [remap[(cid, e["id"])], hit]})
                    remap[(cid, e["id"])] = hit
                    ents[hit]["source_ids"] = sorted(set(ents[hit]["source_ids"]) | {f"{cid}:{e['id']}"})
        for r in doc.get("relationship_graph") or []:
            if not isinstance(r, dict):
                continue
            s, o = (remap.get((cid, r.get(k)), r.get(k)) for k in ("subject", "object"))
            key = (s, r.get("relation"), o)
            if key in rels:
                if r.get("status") != rels[key].get("status"):
                    conflicts.append({"kind": "relationship_status", "triple": list(map(str, key)),
                                      "versions": [rels[key].get("status"), r.get("status")], "cluster": cid})
                rels[key]["clusters"] = sorted(set(rels[key]["clusters"]) | {cid})
            else:
                rels[key] = {**r, "subject": s, "object": o, "clusters": [cid]}
        for c in (doc.get("conflicts") or []) if isinstance(doc.get("conflicts"), list) else []:
            conflicts.append({"kind": "cluster_reported", "cluster": cid, "item": c})
    out = {"meta": {"clusters_merged": [c for c, _, _ in clusters], "entities": len(ents), "relationships": len(rels)},
           "named_entities": sorted(ents.values(), key=lambda e: e["id"]),
           "relationship_graph": list(rels.values()),
           "conflicts": conflicts,
           "_remap": remap, "_by_name": by_name}      # private: scenario_unify.py reuses the id mapping
    for sec in SECTIONS:       # game layers are per-cluster; kept side by side, not merged
        out[sec] = {cid: doc.get(sec) for cid, _, doc in clusters if doc.get(sec)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "archive" / "exports" / "scenario_register.yaml"))
    a = ap.parse_args()
    clusters = load_clusters()
    if not clusters:
        sys.exit("no finished scenario passes")
    res = merge(clusters)
    res.pop("_remap"), res.pop("_by_name")
    Path(a.out).write_text(yaml.safe_dump(res, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"merged {len(clusters)} clusters -> {res['meta']['entities']} entities, "
          f"{res['meta']['relationships']} relationships, {len(res['conflicts'])} conflicts: {a.out}")


if __name__ == "__main__":
    main()
