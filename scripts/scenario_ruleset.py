"""Single rule set: hand-curated groupings (docs/scenario/ruleset_curated.yaml) over the unified pass output.

Curated members are stable pass-item keys (cluster:original-id, e.g. 5:RUL-0004); unified IDs shift when a cluster is added. This script checks every pass item is covered
exactly once, computes cluster provenance, corroboration and best accuracy per consolidated item, and
writes archive/exports/scenario_ruleset.yaml. Item grouping is a human/model judgement; nothing here is fuzzy.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CURATED = ROOT / "docs" / "scenario" / "ruleset_curated.yaml"
UNIFIED = ROOT / "archive" / "exports" / "scenario_unified.yaml"
OUT = ROOT / "archive" / "exports" / "scenario_ruleset.yaml"


def build(curated: dict, unified: dict) -> tuple[dict, list[str]]:
    problems, out = [], {}
    for section in ("rules", "mechanics"):
        by_id = {m: g for g in unified[section] for m in g["members"]}
        seen: dict[str, str] = {}
        items = []
        for c in curated[section]:
            ms = [by_id[m] for m in c["members"] if m in by_id]
            if len({g["id"] for g in ms}) != len(ms):
                ms = list({g["id"]: g for g in ms}.values())
            for m in c["members"]:
                if m not in by_id:
                    problems.append(f"{c['id']}: unknown member {m}")
                if m in seen:
                    problems.append(f"{m} in both {seen[m]} and {c['id']}")
                seen[m] = c["id"]
            clusters = sorted({cl for g in ms for cl in g["clusters"]})
            items.append({**{k: v for k, v in c.items() if k != "members"},
                          "clusters": clusters, "corroboration": len(clusters),
                          "best_accuracy": max((g["best_accuracy"] or 0 for g in ms), default=0),
                          "members": c["members"]})
        for m in by_id:
            if m not in seen:
                problems.append(f"{section}: {m} not covered by any consolidated item")
        out[section] = items
    return out, problems


def main() -> int:
    curated = yaml.safe_load(CURATED.read_text())
    unified = yaml.safe_load(UNIFIED.read_text())
    out, problems = build(curated, unified)
    for p in problems:
        print("PROBLEM", p)
    OUT.write_text(yaml.safe_dump({"note": curated["note"], **out}, sort_keys=False, allow_unicode=True, width=110))
    for s, items in out.items():
        multi = sum(i["corroboration"] > 1 for i in items)
        print(f"{s}: {len(items)} consolidated, {multi} corroborated by 2+ clusters")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
