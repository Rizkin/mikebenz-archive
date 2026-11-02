import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import scenario_cluster  # noqa: E402
import scenario_merge  # noqa: E402
from kg_lib import build_scenario_prompt  # noqa: E402
from src.archive import db  # noqa: E402


def test_cluster_groups_by_shared_entities_within_budget():
    words = {1: 100, 2: 100, 3: 100, 4: 100}
    ents = {1: {10, 11}, 2: {10}, 3: {20}, 4: set()}
    groups = scenario_cluster.cluster(words, ents, {}, budget=250)
    flat = sorted(m for g in groups for m in g)
    assert flat == [1, 2, 3, 4]                       # every media item lands in exactly one cluster
    assert any({1, 2} <= set(g) for g in groups)      # shared entity 10 keeps 1 and 2 together
    assert all(sum(words[m] for m in g) <= 250 for g in groups)


def test_merge_collapses_same_name_and_logs_type_conflict():
    doc1 = {"named_entities": {"organisations": [{"id": "ENT-ORG-nato", "name": "NATO", "type": "alliance", "aliases": []}]},
            "relationship_graph": []}
    doc2 = {"named_entities": {"organisations": [{"id": "ENT-ORG-nato-2", "name": "North Atlantic Treaty Organization",
                                                  "type": "bloc", "aliases": ["NATO"]}]},
            "relationship_graph": []}
    res = scenario_merge.merge([(1, [5], doc1), (2, [6], doc2)])
    assert len(res["named_entities"]) == 1
    assert res["named_entities"][0]["media_ids"] == [5, 6]
    assert any(c["kind"] == "entity_type" for c in res["conflicts"])


def test_prompt_embeds_labelled_transcripts():
    p = build_scenario_prompt([("T1", "source: x 1 | date: d | participants: unlabeled", "hello world")])
    assert "=== T1:" in p and "hello world" in p and "[PASTE TRANSCRIPTS HERE]" not in p


def test_migration_0004_applies(tmp_path):
    path = tmp_path / "m.sqlite3"
    db.init_db(path)
    conn = db.connect(path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"scenario_clusters", "scenario_passes"} <= tables
