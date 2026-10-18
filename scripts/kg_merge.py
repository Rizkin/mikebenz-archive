"""Global merge of per-chunk extractions into one graph (no model calls).

  kg_merge.py [--stats-only]

1. Entity resolution: normalise names; union entities that share a normalised name (same type group)
   or whose alias exactly equals another entity's name; guards stop obvious bad merges
   (Jr./Sr., incompatible person names, generic aliases).
2. Edge aggregation: relationship labels are normalised (inverse pairs flipped, e.g. funded_by ->
   funds), edges between canonical entities are counted across chunks and videos, with evidence.
Rebuilds kg_entities / kg_entity_mentions / kg_edges every run (derived data).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive import db  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"

GROUP = {"person": "P", "organization": "O", "group": "O", "location": "L", "event": "E"}   # rest -> "C"
GENERIC = {"he", "she", "they", "it", "him", "her", "them", "we", "i", "you", "us", "the speaker", "speaker",
           "the host", "host", "the narrator", "narrator", "the president", "president", "the government",
           "government", "the company", "company", "the agency", "agency", "the administration", "administration",
           "the country", "country", "the state", "state", "the media", "media", "people", "americans"}
ORG_SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|corporation|co|company|plc|the)\b")
SUFFIX_TOK = {"jr", "sr", "ii", "iii", "iv"}
INVERSE = {"funded_by": "funds", "owned_by": "owns", "led_by": "leads", "founded_by": "founded", "supported_by": "supports",
           "opposed_by": "opposes", "caused_by": "causes", "employed_by": "employs", "controlled_by": "controls",
           "created_by": "created", "owned": "owns", "run_by": "runs", "managed_by": "manages", "influenced_by": "influences",
           "includes": "part_of", "contains": "part_of", "member_of": "part_of", "belongs_to": "part_of",
           "succeeded_by": "preceded", "worked_at": "works_at", "employed_at": "works_at"}
INVERSE_SWAP = {"funded_by", "owned_by", "led_by", "founded_by", "supported_by", "opposed_by", "caused_by",
                "employed_by", "controlled_by", "created_by", "run_by", "managed_by", "influenced_by", "succeeded_by"}
FLIP_TO_SAME_DIR = {"owned", "includes", "contains", "member_of", "belongs_to", "worked_at", "employed_at"}
CONF = {"high": 3, "medium": 2, "low": 1}
RARE_REL_MIN = 8            # labels seen fewer times are folded into related_to


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b([a-z])\.(?=[a-z]\b)", r"\1", s)               # u.s. -> us
    s = re.sub(r"[^a-z0-9 ]+", " ", s.replace("&", " and "))
    return re.sub(r"\s+", " ", s).strip()


def key_of(name: str, grp: str) -> str:
    k = norm(name)
    if grp == "O":
        k = re.sub(r"\s+", " ", ORG_SUFFIX.sub(" ", k)).strip()
    return k


def etype(t) -> str:
    t = (t or "Other").split("|")[0].strip().lower()
    return t


def rel_type(t: str, src, tgt):
    t = re.sub(r"[^a-z0-9]+", "_", (t or "related_to").lower()).strip("_") or "related_to"
    if t in INVERSE:
        new = INVERSE[t]
        if t in INVERSE_SWAP:
            return new, tgt, src
        return new, src, tgt
    return t, src, tgt


MIN_ALIAS_EVIDENCE = 2      # chunks that must list one entity as an alias of the other


def initialism(name: str) -> str:
    toks = [t for t in norm(name).split() if t not in {"of", "the", "and", "for", "in", "on", "de"}]
    return "".join(t[0] for t in toks) if len(toks) >= 2 else ""


GENERIC_MODS = {"us", "usa", "united", "states", "american", "america", "federal", "government", "govt", "department", "dept",
                "of", "the", "agency", "party", "inc", "corp", "group", "foundation", "institute", "national", "new", "dc",
                "d", "c", "european", "international", "company", "co", "and", "for", "in"}
TITLES = {"president", "mr", "mrs", "ms", "dr", "former", "senator", "sen", "secretary", "rep", "representative", "governor",
          "gov", "judge", "justice", "prime", "minister", "general", "gen", "director", "ceo", "chairman"}


def compatible(a: str, b: str, grp: str) -> bool:
    """Same real-world thing? acronym <-> expansion, or one name contained in the other with only harmless extra words."""
    ka, kb = key_of(a, grp), key_of(b, grp)
    if not ka or not kb or ka == kb:
        return bool(ka)
    if (initialism(a) and initialism(a) == kb.replace(" ", "")) or (initialism(b) and initialism(b) == ka.replace(" ", "")):
        return True
    ta, tb = ka.split(), kb.split()
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if not set(short) <= set(long_):
        return False
    extra = set(long_) - set(short)
    if grp == "P":
        if not person_compatible(ka, kb):
            return False
        if len(short) == 1 and short[0] not in (long_[0], long_[-1]):
            return False
        return all(t in TITLES or len(t) == 1 or t not in GENERIC_MODS and t not in (long_[0], long_[-1]) and False or t in (long_[0], long_[-1]) or t in TITLES for t in extra)
    return extra <= GENERIC_MODS


class UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def person_compatible(a: str, b: str) -> bool:
    ta, tb = a.split(), b.split()
    if (set(ta) & SUFFIX_TOK) != (set(tb) & SUFFIX_TOK):
        return False
    sa, sb = set(ta), set(tb)
    return sa <= sb or sb <= sa


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show-merges", action="store_true", help="print the most-merged clusters for review")
    ap.add_argument("--stats-only", action="store_true", help="compute and print, write nothing")
    a = ap.parse_args()
    db.init_db(DB)
    conn = db.connect(DB)
    rows = conn.execute(
        "SELECT e.chunk_id, e.result_json, k.media_id, k.start_sec FROM kg_extractions e JOIN kg_chunks k ON k.id=e.chunk_id"
        " WHERE e.status='ok' AND e.id = (SELECT e2.id FROM kg_extractions e2 WHERE e2.chunk_id=e.chunk_id AND e2.status='ok'"
        "   ORDER BY (e2.provider='openai') DESC, e2.id LIMIT 1)"          # one result per chunk (pilot chunks have two)
        " ORDER BY e.chunk_id").fetchall()
    ents = []        # (chunk_id, local_id, name, grp, type, desc, aliases, media_id)
    rels = []        # (chunk_id, media_id, t, src_local, tgt_local, type, evidence, conf)
    for cid, rj, mid, t0 in rows:
        d = json.loads(rj)
        for e in d["entities"]:
            ents.append((cid, str(e["id"]), e["name"].strip(), GROUP.get(etype(e.get("type")), "C"), etype(e.get("type")),
                         (e.get("description") or "")[:200], [x for x in (e.get("aliases") or []) if isinstance(x, str)], mid))
        for r in d["relationships"]:
            rels.append((cid, mid, t0, str(r["source"]), str(r["target"]), r["type"], (r.get("evidence") or "")[:300],
                         (r.get("confidence") or "").lower()))
    print(f"{len(rows)} chunks, {len(ents)} entity mentions, {len(rels)} relationship mentions")

    # ---- 1. entity resolution
    uf = UF()
    name_keys = defaultdict(set)                     # (grp,key) -> surface names
    for _, _, name, grp, _, _, _, _ in ents:
        k = key_of(name, grp)
        if k:
            name_keys[(grp, k)].add(name)
            uf.find((grp, k))
    # exact-name clusters first (plural/case/punctuation variants share a key)
    merged_alias = 0
    rep = {}                                         # cluster root -> most frequent surface name
    surf = defaultdict(Counter)
    for _, _, name, grp, _, _, _, _ in ents:
        k = key_of(name, grp)
        if k:
            surf[uf.find((grp, k))][name] += 1
    for root, cnt in surf.items():
        rep[root] = max(cnt.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
    # alias evidence between clusters: how many chunks list the other cluster's name as an alias
    evid = Counter()
    for cid, _, name, grp, _, _, aliases, _ in ents:
        k = key_of(name, grp)
        if not k:
            continue
        x = uf.find((grp, k))
        for al in set(aliases):
            ak = key_of(al, grp)
            if len(ak) < 3 or ak in GENERIC or (grp, ak) not in uf.p:
                continue
            y = uf.find((grp, ak))
            if y != x:
                evid[tuple(sorted((x, y)))] += 1
    # accept a pair only if the two clusters' representative names are really the same thing
    cands = defaultdict(list)                        # short-name cluster -> [(evidence, other)]
    for (x, y), n in evid.items():
        if n < MIN_ALIAS_EVIDENCE or x[0] != y[0]:
            continue
        if compatible(rep[x], rep[y], x[0]):
            lx, ly = len(key_of(rep[x], x[0]).split()), len(key_of(rep[y], y[0]).split())
            if lx <= ly:
                cands[x].append((n, y))          # shorter (or equal) name picks; longer names never pick up a short one
            if ly <= lx:
                cands[y].append((n, x))
    pairs = []
    for x, lst in cands.items():
        lst.sort(reverse=True)
        if len(lst) > 1 and lst[0][0] < 2 * lst[1][0]:
            continue                                 # ambiguous (e.g. "Trump"): leave separate
        pairs.append((lst[0][0], x, lst[0][1]))
    for n, x, y in sorted(pairs, reverse=True):
        if uf.find(x) != uf.find(y):
            uf.union(x, y)
            merged_alias += 1
    cluster_of = {}
    members = defaultdict(list)
    for i, (cid, lid, name, grp, typ, desc, aliases, mid) in enumerate(ents):
        k = key_of(name, grp)
        if not k:
            continue
        root = uf.find((grp, k))
        cluster_of[(cid, lid)] = root
        members[root].append(i)
    print(f"entity resolution: {len(ents)} mentions -> {len(members)} entities ({merged_alias} alias merges)")

    if a.show_merges:
        big = sorted(members.items(), key=lambda kv: -len({ents[i][2] for i in kv[1]}))[:25]
        for root, idxs in big:
            nm = Counter(ents[i][2] for i in idxs)
            print(f"  [{root[0]}] {len(nm)} names / {len(idxs)} mentions:", [n for n, _ in nm.most_common(7)])
    canon = {}
    ent_rows = []
    for n, (root, idxs) in enumerate(sorted(members.items(), key=lambda kv: -len(kv[1])), 1):
        names = Counter(ents[i][2] for i in idxs)
        top = max(names.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
        types = Counter(ents[i][4] for i in idxs)
        descs = Counter(ents[i][5] for i in idxs if ents[i][5])
        al = Counter()
        for i in idxs:
            al.update([ents[i][2]] + ents[i][6])
        al.pop(top, None)
        vids = {ents[i][7] for i in idxs}
        canon[root] = n
        ent_rows.append((n, top, types.most_common(1)[0][0].capitalize(), (descs.most_common(1)[0][0] if descs else ""),
                         json.dumps([x for x, _ in al.most_common(15)], ensure_ascii=False), len(idxs), len(vids)))

    # ---- 2. edge aggregation
    freq = Counter(rel_type(r[5], 0, 1)[0] for r in rels)
    common = {t for t, n in freq.items() if n >= RARE_REL_MIN}
    edges = {}
    skipped = 0
    for cid, mid, t0, s, t, typ, ev, conf in rels:
        rs, rt = cluster_of.get((cid, s)), cluster_of.get((cid, t))
        if rs is None or rt is None:
            skipped += 1
            continue
        ty, s2, t2 = rel_type(typ, rs, rt)
        if s2 == t2:
            continue
        label = None
        if ty not in common:                      # long tail of one-off labels -> queryable bucket, label kept in evidence
            label, ty = ty, "related_to"
        key = (canon[s2], canon[t2], ty)
        e = edges.setdefault(key, {"n": 0, "vids": set(), "conf": Counter(), "ev": []})
        e["n"] += 1
        e["vids"].add(mid)
        e["conf"][conf or "medium"] += 1
        if ev and len(e["ev"]) < 3 and all(x["media_id"] != mid or x["chunk_id"] == cid for x in e["ev"]):
            e["ev"].append({"chunk_id": cid, "media_id": mid, "t": int(t0 or 0), "quote": ev, **({"label": label} if label else {})})
    edge_rows = []
    for (s, t, ty), e in edges.items():
        best = max(e["conf"], key=lambda c: (e["conf"][c], CONF.get(c, 0)))
        edge_rows.append((s, t, ty, e["n"], len(e["vids"]), best, json.dumps(e["ev"], ensure_ascii=False)))
    print(f"edges: {len(rels)} relationship mentions -> {len(edge_rows)} distinct edges "
          f"({sum(1 for r in edge_rows if r[4] > 1)} span 2+ videos, {skipped} skipped: unresolved ids); "
          f"{len({r[2] for r in edge_rows})} relationship types after normalisation")
    byname = {r[0]: r for r in ent_rows}
    print("top entities by #videos:", [(r[1], r[6]) for r in sorted(ent_rows, key=lambda r: -r[6])[:12]])
    print("top cross-video edges:", [(byname[r[0]][1], r[2], byname[r[1]][1], r[4]) for r in sorted(edge_rows, key=lambda r: -r[4])[:8]])
    if a.stats_only:
        return

    mention_rows = [(canon[cluster_of[(ents[i][0], ents[i][1])]], ents[i][0], ents[i][1], ents[i][2])
                    for i in range(len(ents)) if (ents[i][0], ents[i][1]) in cluster_of]

    def write(c):
        for t in ("kg_edges", "kg_entity_mentions", "kg_entities"):
            c.execute(f"DELETE FROM {t}")
        c.executemany("INSERT INTO kg_entities (id,name,type,description,aliases_json,n_mentions,n_videos) VALUES (?,?,?,?,?,?,?)", ent_rows)
        c.executemany("INSERT INTO kg_entity_mentions (entity_id,chunk_id,local_id,surface) VALUES (?,?,?,?)", mention_rows)
        c.executemany("INSERT INTO kg_edges (src_id,tgt_id,type,n_mentions,n_videos,confidence,evidence_json) VALUES (?,?,?,?,?,?,?)", edge_rows)
    db.write(DB, write)
    print("written: kg_entities, kg_entity_mentions, kg_edges")


if __name__ == "__main__":
    main()
