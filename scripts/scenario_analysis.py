"""Cross-check report over the unified pass output and the consolidated rule set -> archive/exports/scenario_analysis.md."""
from __future__ import annotations

import csv
import sqlite3
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EXP = ROOT / "archive" / "exports"
DB = ROOT / "archive" / "manifest.sqlite3"


def pass_state() -> tuple[list[int], list[int], list[int], dict[int, list[str]]]:
    """(clusters with an ok pass, clusters with no ok pass, all clusters, provider per cluster).

    Read straight from the manifest so the report never quotes a stale hand-written list.
    """
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        all_ids = [r[0] for r in conn.execute("SELECT id FROM scenario_clusters ORDER BY id")]
        ok = {r[0] for r in conn.execute("SELECT DISTINCT cluster_id FROM scenario_passes WHERE status='ok'")}
        providers: dict[int, list[str]] = {}
        for cid, prov, err in conn.execute("SELECT cluster_id, provider, error FROM scenario_passes ORDER BY cluster_id, provider"):
            providers.setdefault(cid, []).append(prov)
    finally:
        conn.close()
    return sorted(ok), [c for c in all_ids if c not in ok], all_ids, providers


def days(a, b):
    try:
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
    except (TypeError, ValueError):
        return None


def classify(row):
    """time_separated: values dated >=60 days apart (change over time); same_period: dated within 60 days; undated."""
    dated = [v["as_of"] for v in row["values"] if v.get("as_of")]
    if len(dated) < 2:
        return "undated"
    span = max(days(a, b) or 0 for a in dated for b in dated)
    return "time_separated" if span >= 60 else "same_period"


def main() -> None:
    u = yaml.safe_load((EXP / "scenario_unified.yaml").read_text())
    rs = yaml.safe_load((EXP / "scenario_ruleset.yaml").read_text())
    ids = list(csv.DictReader((EXP / "scenario_entity_ids.csv").open()))
    dup = list(csv.DictReader((EXP / "scenario_entity_dupe_candidates.csv").open()))
    L = []
    w = L.append
    clusters = u["meta"]["clusters_merged"]
    ok_ids, missing_ids, all_ids, providers = pass_state()
    w(f"# Scenario cross-check and combined analysis\n\nClusters merged: {clusters}. "
      f"Absent (failed, refused or not yet run): {', '.join(map(str, missing_ids)) or 'none'}. "
      "Every conclusion below covers only the transcripts of the merged clusters.\n")
    w("## Scale\n")
    w(f"- Entities: {len(ids)} with unique IDs ({dict(Counter(r['type'] for r in ids))}); "
      f"{sum(len(r['clusters'].split(',')) > 1 for r in ids)} appear in 2+ clusters. Map: `scenario_entity_ids.csv`.")
    w(f"- Pooled items before consolidation: {u['meta']['pooled']}")
    for s in ("rules", "mechanics"):
        items = rs[s]
        w(f"- {s}: {sum(len(i['members']) for i in items)} pass items -> {len(items)} consolidated; "
          f"{sum(i['corroboration'] > 1 for i in items)} corroborated by 2+ clusters, "
          f"{sum(i['corroboration'] >= 3 for i in items)} by 3+.")
    w("\n## Single rule set\n\nSource: `scenario_ruleset.yaml` (curated groupings in `docs/scenario/ruleset_curated.yaml`). "
      "Corroboration counts clusters, not accuracy; scores are not raised for agreement.\n")
    w("| ID | Domain | Clusters | Best acc. | Feedback | Rule |\n|---|---|---|---|---|---|")
    for r in sorted(rs["rules"], key=lambda r: (-r["corroboration"], r["id"])):
        w(f"| {r['id']} | {r['domain']} | {','.join(map(str, r['clusters']))} | {r['best_accuracy']} | {r.get('feedback', '')} | {r['text']} |")
    w("\n## Mechanics\n\n| ID | Domain | Clusters | Mechanic |\n|---|---|---|---|")
    for m in sorted(rs["mechanics"], key=lambda r: (-r["corroboration"], r["id"])):
        w(f"| {m['id']} | {m['domain']} | {','.join(map(str, m['clusters']))} | {m['text']} |")
    w("\n## Cross-checks\n")
    single = [r["id"] for r in rs["rules"] if r["corroboration"] == 1]
    w(f"**Single-cluster rules ({len(single)})**: {', '.join(single)}. These rest on one set of transcripts; treat as unconfirmed.\n")
    feed = Counter(r.get("feedback") for r in rs["rules"])
    w(f"**Feedback direction**: {dict(feed)}. Dampening rules are the minority; the model is dominated by self-reinforcing loops, "
      "which is a modelling bias worth keeping in mind when these become game files.\n")
    sd = u["stat_disagreements"]
    kinds = Counter(classify(r) for r in sd)
    w(f"**Stat disagreements (spread >= 25)**: {len(sd)}; {dict(kinds)}. time_separated means the values were dated 60+ days apart, "
      "so likely change over time rather than conflict; same_period needs review; undated cannot be separated.\n")
    w("| Entity | Stat | Spread | Class | Values (cluster: value @ as_of) |\n|---|---|---|---|---|")
    for r in sorted(sd, key=lambda r: -float(r["spread"])):
        vals = "; ".join(f"{v['cluster']}: {v['value']} @ {v.get('as_of') or '?'}" for v in r["values"])
        w(f"| {r['name']} | {r['stat']} | {r['spread']:g} | {classify(r)} | {vals} |")
    cf = Counter(c["kind"] for c in u["conflicts"])
    w(f"\n**Merge conflicts logged**: {dict(cf)}. Entity-type conflicts are mostly category drift (NGO vs foundation vs programme), "
      "not contradictions; relationship-status conflicts are the ones that matter for the graph.\n")
    w(f"**Unresolved stat actors ({len(u['stat_entities_unresolved'])})**: {', '.join(u['stat_entities_unresolved'])}. "
      "Cluster-local invented actors or roster tags with no entity in the merged list.\n")
    w(f"**Likely-duplicate entity pairs**: {len(dup)} in `scenario_entity_dupe_candidates.csv`. Never auto-merged: "
      "many are parent/child (BBC vs BBC Media Action) and are correctly separate.\n")
    w("## Coverage gaps and weak areas\n")
    if missing_ids:
        detail = "; ".join(f"{c} ({', '.join(providers.get(c, ['not started']))})" for c in missing_ids[:12])
        more = f" and {len(missing_ids) - 12} more" if len(missing_ids) > 12 else ""
        w(f"- {len(missing_ids)} of {len(all_ids)} clusters have no finished pass: {detail}{more}.")
    else:
        w(f"- Every one of the {len(all_ids)} clusters has a finished pass.")
    w("- Each cluster has a different as_of date, so stat spreads mix change and disagreement.")
    cross = [c for c in ok_ids if len(providers.get(c, [])) > 1]
    if cross:
        w(f"- {len(cross)} clusters were cross-run by more than one provider ({', '.join(map(str, cross[:10]))}), "
          "so provider bias can be compared there; the rest are single-provider.")
    else:
        w("- Single provider per cluster: no cluster has been cross-run, so provider bias is unmeasured.")
    w("- Rule consolidation is judgement: groupings are in the curated file and can be disputed there.")
    (EXP / "scenario_analysis.md").write_text("\n".join(L) + "\n")
    print("wrote scenario_analysis.md", len(L), "lines")


if __name__ == "__main__":
    main()
