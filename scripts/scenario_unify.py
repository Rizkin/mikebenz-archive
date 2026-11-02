"""Combine every finished scenario pass into ONE register with a single rule set, and cross-check them.

Builds on scenario_merge (entities by exact name, relationships by triple) and adds what that script leaves
per-cluster: rules, mechanics, decisions, focus paths and events are pooled, near-duplicates from DIFFERENT
clusters are grouped (token overlap), and each group becomes one item that lists which clusters back it.
Stats are lined up per entity and stat so disagreements between clusters are visible.

Grouping is a proposal, not a verdict: nothing is rewritten, the best-scored member's wording is kept, the
other wordings are listed under `variants`, and scores are never raised for agreement (corroboration is its
own field). Derived output; rebuilt on every run.

  scenario_unify.py [--out archive/exports/scenario_unified.yaml] [--threshold 0.4]
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import scenario_merge as sm  # noqa: E402

STATS = ("military_strength power_projection nuclear_deterrent manpower economic_size fiscal_space debt_stress "
         "energy_security resource_leverage financial_leverage industrial_capacity growth_trend tech_level "
         "cyber_capability political_stability regime_legitimacy war_support war_exhaustion state_capacity "
         "diplomatic_influence alliance_reliability reputation intelligence_capability information_control").split()
STOP = set("that this with from into will when then than their they them have has been were what which while "
           "also over under more most less such only each other about after before between through both".split())
TEXT_KEYS = {
    "rules": ("rule",),
    "mechanics": ("mechanic", "what_it_does", "does", "what"),
    "decisions": ("name", "what"),
    "focus_paths": ("entity", "name"),
    "events": ("name", "description", "date"),
}
PREFIX = {"rules": "RUL", "mechanics": "MCH", "decisions": "DEC", "focus_paths": "PATH", "events": "EVT"}


def make_resolver(cid, doc, remap, by_name):
    """Map any entity reference a pass used (its own id, a roster tag, an invented id, a bare name) to a merged id."""
    tags = {}
    for r in (doc.get("roster") or []) if isinstance(doc.get("roster"), list) else []:
        if isinstance(r, dict) and r.get("tag"):
            tags[r["tag"]] = next((r[k] for k in ("id", "registry_id", "entity_id") if r.get(k)), r.get("name"))

    def resolve(ref):
        if not isinstance(ref, str):
            return None
        for cand in (ref, tags.get(ref)):
            if cand and (cid, cand) in remap:
                return remap[(cid, cand)]
            if cand and sm.norm(cand) in by_name:
                return by_name[sm.norm(cand)]
        if ref.startswith("ENT-") or tags.get(ref, "").startswith("ENT-"):
            slug = (tags.get(ref) or ref).split("-", 2)[-1]          # ENT-COUNTRY-united-states -> united-states
            return by_name.get(sm.norm(slug))
        return None
    return resolve


def deep_remap(obj, resolve):
    """Replace entity references with merged ids, anywhere in a record."""
    if isinstance(obj, str):
        return resolve(obj) or obj if (obj.startswith("ENT-") or (len(obj) == 3 and obj.isupper())) else obj
    if isinstance(obj, list):
        return [deep_remap(x, resolve) for x in obj]
    if isinstance(obj, dict):
        return {deep_remap(k, resolve): deep_remap(v, resolve) for k, v in obj.items()}
    return obj


def flatten(section: str, value) -> list[dict]:
    """Records of a section, whatever shape the model chose (list, dict of lists, dict of records)."""
    out = []
    if isinstance(value, list):
        for x in value:
            out += flatten(section, x) if isinstance(x, list) else ([x] if isinstance(x, dict) else [])
    elif isinstance(value, dict):
        listy = [(k, v) for k, v in value.items() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if listy:
            for k, v in listy:
                kind = "fired" if "fired" in k else "potential" if "potential" in k else None
                for r in v:
                    out.append({**r, "kind": kind} if kind else r)
        elif all(isinstance(v, dict) for v in value.values()):
            out += [{"id": k, **v} if "id" not in v else v for k, v in value.items()]
    return out


def text_of(section: str, r: dict) -> str:
    return " ".join(str(r[k]) for k in TEXT_KEYS[section] if r.get(k))


def tokens(s: str) -> frozenset:
    return frozenset(w for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in STOP)


def group(items: list[dict], threshold: float) -> list[list[dict]]:
    """Union-find over pairs from different clusters whose token sets overlap (Jaccard >= threshold)."""
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, a in enumerate(items):
        for j in range(i + 1, len(items)):
            b = items[j]
            if a["cluster"] == b["cluster"] or not a["tok"] or not b["tok"]:
                continue
            if len(a["tok"] & b["tok"]) / len(a["tok"] | b["tok"]) >= threshold:
                parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i, it in enumerate(items):
        groups[find(i)].append(it)
    return sorted(groups.values(), key=lambda g: (-len({m["cluster"] for m in g}), g[0]["cluster"]))


def num(v):
    if isinstance(v, dict):
        v = v.get("value")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(v)) if isinstance(v, str) else None
    return float(m.group(1)) if m else None


def stat_rows(cid, stats):
    """Yield (entity_ref, stat, value, as_of, accuracy) from any of the shapes the passes used."""
    def from_record(ref, rec, as_of):
        if not isinstance(rec, dict):
            return
        as_of = rec.get("as_of", as_of)
        for st in rec.get("stats") or []:
            if isinstance(st, dict) and st.get("stat") in STATS and num(st) is not None:
                yield ref, st["stat"], num(st), st.get("as_of", as_of), st.get("accuracy")
        for k in STATS:
            if k in rec and num(rec[k]) is not None:
                v = rec[k]
                acc = v.get("accuracy") if isinstance(v, dict) else (str(v).split("|")[-1].strip() if "|" in str(v) else None)
                yield ref, k, num(v), (v.get("as_of") if isinstance(v, dict) else None) or as_of, acc
    if isinstance(stats, list):
        for rec in stats:
            yield from from_record(rec.get("entity") if isinstance(rec, dict) else None, rec, None)
    elif isinstance(stats, dict):
        top = stats.get("as_of")
        for k, v in stats.items():
            if k == "entities" and isinstance(v, list):
                for rec in v:
                    if isinstance(rec, dict):
                        yield from from_record(rec.get("entity"), rec, top)
            elif isinstance(v, dict):
                yield from from_record(k, v, top)


def unify(clusters, merged, threshold):
    remap, by_name = merged["_remap"], merged["_by_name"]
    ent_name = {e["id"]: e["name"] for e in merged["named_entities"]}
    out = {}
    for section in TEXT_KEYS:
        items = []
        for cid, _, doc in clusters:
            resolve = make_resolver(cid, doc, remap, by_name)
            for pos, r in enumerate(flatten(section, deep_remap(doc.get(section), resolve)), 1):
                text = text_of(section, r)
                if text:
                    items.append({"cluster": cid, "orig_id": r.get("id") or f"{section[:3].upper()}-pos{pos:04d}", "text": text, "tok": tokens(text),
                                  "accuracy": r.get("accuracy") if isinstance(r.get("accuracy"), (int, float)) else 0, "rec": r})
        res = []
        for n, g in enumerate(group(items, threshold), 1):
            best = max(g, key=lambda m: m["accuracy"])
            variants = [{"cluster": m["cluster"], "text": m["text"]} for m in g if m is not best and m["text"] != best["text"]]
            res.append({"id": f"{PREFIX[section]}-U{n:04d}", "text": best["text"], "corroboration": len({m["cluster"] for m in g}),
                        "best_accuracy": best["accuracy"] or None, "clusters": sorted({m["cluster"] for m in g}),
                        "members": [f"{m['cluster']}:{m['orig_id']}" for m in g], "variants": variants, "record": best["rec"]})
        out[section] = res
    # stats: line up every cluster's value for the same entity and stat
    table = defaultdict(list)
    unresolved = set()
    for cid, _, doc in clusters:
        resolve = make_resolver(cid, doc, remap, by_name)
        for ref, stat, value, as_of, acc in stat_rows(cid, deep_remap(doc.get("stats"), resolve)):
            key = ref if ref in ent_name else resolve(ref)
            if key is None:
                unresolved.add(str(ref))
                continue
            table[(key, stat)].append({"cluster": cid, "value": value, "as_of": str(as_of) if as_of else None, "accuracy": acc})
    stats_out, disagreements = {}, []
    for (key, stat), rows in sorted(table.items()):
        stats_out.setdefault(key, {})[stat] = rows
        vals = [r["value"] for r in rows]
        if len({r["cluster"] for r in rows}) > 1 and max(vals) - min(vals) >= 25:
            disagreements.append({"entity": key, "name": ent_name[key], "stat": stat, "spread": max(vals) - min(vals), "values": rows})
    out["stats"] = stats_out
    out["stat_disagreements"] = sorted(disagreements, key=lambda d: -d["spread"])
    out["stat_entities_unresolved"] = sorted(unresolved)
    return out


MERGES = ROOT / "docs" / "scenario" / "entity_merges.yaml"


def apply_merges(merged: dict, path: Path = MERGES) -> int:
    """Fold human-approved duplicate entities into their canonical entity (first name in each group).

    The canonical id wins everywhere (_remap, _by_name, relationships); each folded entity is kept in
    `variants` so the id map can still list it as its own row. Returns the number of entities folded."""
    if not path.exists():
        return 0
    groups = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("merges") or []
    ents = {e["id"]: e for e in merged["named_entities"]}
    by_name = {e["name"]: e for e in merged["named_entities"]}
    gone: dict[str, str] = {}
    for names in groups:
        missing = [n for n in names if n not in by_name]
        assert not missing, f"entity_merges.yaml: no entity named {missing}"
        canon = by_name[names[0]]
        canon.setdefault("variants", [])
        for n in names[1:]:
            v = by_name[n]
            assert v["id"] != canon["id"] and v["id"] not in gone, f"bad merge group {names}"
            canon["variants"].append({"name": v["name"], "original_id": v["id"], "type": v.get("group"),
                                      "clusters": v.get("clusters") or [], "source_ids": v.get("source_ids") or []})
            canon["aliases"] = sorted(set(canon.get("aliases") or []) | set(v.get("aliases") or []) | {v["name"]} - {canon["name"]})
            canon["clusters"] = sorted(set(canon.get("clusters") or []) | set(v.get("clusters") or []))
            canon["source_ids"] = sorted(set(canon.get("source_ids") or []) | set(v.get("source_ids") or []))
            canon["media_ids"] = sorted(set(canon.get("media_ids") or []) | set(v.get("media_ids") or []))
            gone[v["id"]] = canon["id"]
    merged["named_entities"] = [e for e in merged["named_entities"] if e["id"] not in gone]
    for k, v in list(merged["_remap"].items()):
        merged["_remap"][k] = gone.get(v, v)
    for k, v in list(merged["_by_name"].items()):
        merged["_by_name"][k] = gone.get(v, v)
    rels = {}
    for r in merged["relationship_graph"]:
        r = {**r, "subject": gone.get(r["subject"], r["subject"]), "object": gone.get(r["object"], r["object"])}
        key = (r["subject"], r.get("relation"), r["object"])
        if key in rels:
            rels[key]["clusters"] = sorted(set(rels[key]["clusters"]) | set(r["clusters"]))
        else:
            rels[key] = r
    merged["relationship_graph"] = list(rels.values())
    merged["meta"]["entities"] = len(merged["named_entities"])
    merged["meta"]["relationships"] = len(rels)
    merged["meta"]["entity_merges_applied"] = len(gone)
    return len(gone)


SPLITS = ROOT / "docs" / "scenario" / "entity_splits.yaml"


def apply_splits(merged: dict, path: Path = SPLITS) -> int:
    """Replace each composite entity by its components (see entity_splits.yaml).

    The composite leaves the entity list but stays in `entity_splits` (and in the id map, one row per
    component). Edges that touched it are copied onto every component. Any name or id lookup that
    resolved to the composite now resolves to its first component; nothing in the current data does."""
    if not path.exists():
        return 0
    specs = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("splits") or []
    by_name = {e["name"]: e for e in merged["named_entities"]}
    new, splits, comp_of = [], [], {}
    for sp in specs:
        comp = by_name.get(sp["composite"])
        assert comp, f"entity_splits.yaml: no entity named {sp['composite']!r}"
        ids = []
        for name in sp["into"]:
            tgt = by_name.get(name)
            if tgt is None:
                base = f"ENT-{sm.ID_TYPE[comp['group']]}-{sm.norm(name).replace(' ', '-')}"
                key, n = base, 1
                existing = {e["id"] for e in merged["named_entities"]} | {e["id"] for e in new}
                while key in existing:
                    n += 1
                    key = f"{base}-{n}"
                tgt = {"id": key, "name": name, "group": comp["group"], "aliases": [], "media_ids": [],
                       "clusters": [], "source_ids": [], "split_from": comp["id"]}
                new.append(tgt)
                by_name[name] = tgt
            tgt["clusters"] = sorted(set(tgt.get("clusters") or []) | set(comp.get("clusters") or []))
            tgt["media_ids"] = sorted(set(tgt.get("media_ids") or []) | set(comp.get("media_ids") or []))
            ids.append(tgt["id"])
        comp_of[comp["id"]] = ids
        splits.append({"composite": comp["name"], "original_id": comp["id"], "type": comp["group"], "components": ids,
                       "aliases": comp.get("aliases") or [], "clusters": comp.get("clusters") or [],
                       "source_ids": comp.get("source_ids") or []})
    merged["named_entities"] = sorted([e for e in merged["named_entities"] if e["id"] not in comp_of] + new,
                                      key=lambda e: e["id"])
    for table in ("_remap", "_by_name"):
        for k, v in list(merged[table].items()):
            if v in comp_of:
                merged[table][k] = comp_of[v][0]
    rels = {}
    for r in merged["relationship_graph"]:
        for s_ in comp_of.get(r["subject"], [r["subject"]]):
            for o_ in comp_of.get(r["object"], [r["object"]]):
                rr = {**r, "subject": s_, "object": o_}
                rels.setdefault((s_, r.get("relation"), o_), rr)
    merged["relationship_graph"] = list(rels.values())
    merged["entity_splits"] = splits
    merged["meta"].update(entities=len(merged["named_entities"]), relationships=len(rels), entity_splits_applied=len(splits))
    return len(splits)


def write_id_map(entities, path: Path, splits=()) -> None:
    """One row per entity *name* (many-to-one onto the canonical id). A merged-away variant keeps its own
    row and points at the canonical id. The key is the name, so the id column repeats by design."""
    import csv
    ids = [e["id"] for e in entities]
    assert len(ids) == len(set(ids)), "duplicate canonical entity ids"
    rows = []
    for e in entities:
        rows.append([e["name"], e["id"], e.get("group"), "canonical", e["id"], "; ".join(map(str, e.get("aliases") or [])),
                     ",".join(map(str, e.get("clusters") or [])), "; ".join(e.get("source_ids") or [])])
        for v in e.get("variants") or []:
            rows.append([v["name"], e["id"], v.get("type"), "merged_variant", v["original_id"], "",
                         ",".join(map(str, v["clusters"])), "; ".join(v["source_ids"])])
    names = [r[0] for r in rows]
    assert len(names) == len(set(names)), f"duplicate entity names in id map: {sorted({n for n in names if names.count(n) > 1})[:5]}"
    for sp in splits:                    # a composite maps to several ids, so its key is (name, id)
        for cid_ in sp["components"]:
            rows.append([sp["composite"], cid_, sp["type"], "split_composite", sp["original_id"], "; ".join(map(str, sp["aliases"])),
                         ",".join(map(str, sp["clusters"])), "; ".join(sp["source_ids"])])
    assert len({(r[0], r[1]) for r in rows}) == len(rows), "duplicate (name, id) rows in id map"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "id", "type", "role", "original_id", "aliases", "clusters", "source_ids"])
        w.writerows(sorted(rows, key=lambda r: (r[1], r[3] != "canonical", r[0])))


def write_dupe_candidates(entities, path: Path) -> int:
    """Pairs in the same group where one name's words are all inside the other's ("Trump" / "Donald Trump").
    Never merged automatically: a human decides."""
    import csv
    rows = []
    by_group = defaultdict(list)
    for e in entities:
        by_group[e["group"]].append((e, frozenset(sm.norm(e["name"]).split())))
    for items in by_group.values():
        for i, (a, ta) in enumerate(items):
            for b, tb in items[i + 1:]:
                if ta and tb and (ta < tb or tb < ta) and (len(ta & tb) >= 1) and min(len(ta), len(tb)) >= 1:
                    short, long_ = (a, b) if len(ta) < len(tb) else (b, a)
                    rows.append([short["id"], short["name"], long_["id"], long_["name"]])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id_a", "name_a", "id_b", "name_b"])
        w.writerows(rows)
    return len(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "archive" / "exports" / "scenario_unified.yaml"))
    ap.add_argument("--threshold", type=float, default=0.4)
    a = ap.parse_args()
    clusters = sm.load_clusters()
    if not clusters:
        sys.exit("no finished scenario passes")
    merged = sm.merge(clusters)
    nm = apply_merges(merged)
    print(f"  {nm} duplicate entities folded into canonical ids (docs/scenario/entity_merges.yaml)")
    ns = apply_splits(merged)
    print(f"  {ns} composite entities split into components (docs/scenario/entity_splits.yaml)")
    uni = unify(clusters, merged, a.threshold)
    for k in ("_remap", "_by_name"):
        merged.pop(k)
    for sec in sm.SECTIONS:                      # replaced by the pooled versions below
        merged.pop(sec, None)
    merged["meta"]["pooled"] = {s: {"items": sum(len(g["members"]) for g in uni[s]), "unified": len(uni[s]),
                                    "in_2plus_clusters": sum(g["corroboration"] > 1 for g in uni[s])} for s in TEXT_KEYS}
    merged.update(uni)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(yaml.safe_dump(merged, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
    write_id_map(merged["named_entities"], Path(a.out).with_name("scenario_entity_ids.csv"), merged.get("entity_splits", ()))
    nd = write_dupe_candidates(merged["named_entities"], Path(a.out).with_name("scenario_entity_dupe_candidates.csv"))
    print(f"  {nd} likely-duplicate entity pairs for review: scenario_entity_dupe_candidates.csv")
    print(f"clusters {merged['meta']['clusters_merged']} -> {a.out} (+ scenario_entity_ids.csv)")
    for s, v in merged["meta"]["pooled"].items():
        print(f"  {s}: {v['items']} items -> {v['unified']} unified ({v['in_2plus_clusters']} backed by 2+ clusters)")
    print(f"  stats: {len(uni['stats'])} entities, {len(uni['stat_disagreements'])} disagreements >=25, "
          f"{len(uni['stat_entities_unresolved'])} unresolved entity refs")


if __name__ == "__main__":
    main()
