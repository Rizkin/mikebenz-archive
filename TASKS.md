# TASKS.md

Status values: pending | in_progress | blocked | done. Owner: lead or A1–A9 role.

## Phase A — foundation (fixtures only, no network)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| A-01 | Environment detection + sanitized capability report | lead | done | `CAPABILITY_REPORT.md` |
| A-02 | State files | lead | done | `PROJECT_STATE.md`, `DECISIONS.md`, `TASKS.md` |
| A-03 | Store prompts as versioned files | lead | done | `prompts/coordinator.md`, `prompts/header.md`, `prompts/roles.md` |
| A-04 | SQLite manifest + single-writer lock + migrations | lead | done | `db/manifest.sql`, `db/migrations/0001_init.sql`, `src/archive/db.py` (OS sidecar lock; init + re-run idempotent, contention rejected) |
| A-05 | Redacted fixture kit | lead | done | `fixtures/` complete per §4.1, incl. 2 ffprobe-verified clips |
| A-06 | uv pinned env + lockfile | lead | done | `pyproject.toml` (py==3.13.*, phase_b group pins yt-dlp/playwright — verify versions at install, chosen offline) |
| A-07 | Operator inputs (destination, free space, subscriber URL) | operator | done | recorded in PROJECT_STATE.md, DECISIONS.md D-008/D-010 |
| A-08 | Prompt acceptance tests PAT-1..7, two runs each | lead | done | `tests/pat/PAT-*.md` all pass 2/2; iteration log updated (§4.4) |

## Phase B — links-first sequencing (D-012, operator 2026-10-14)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| B-01/02/03 | Auth-handoff adapter (a/b/c) | lead | built; playback+metadata checks running; download check deferred to download phase | `ACCESS_ACCEPTANCE.md` |
| B-04 | Metadata-only public probes | lead | done | `tests/probes/B-04_probes.md` |
| B-08 | **Rumble link harvest (PRIORITY, metadata-only)** | A2 | done | `rumble_coverage.csv` — 220 items, All=Videos∪Live exactly, zero exclusions, commit 7741a0c |
| B-09 | X link harvest via live session (listing-first, no downloads) | A1 | passes 1–2 done (1,785 posts, 401 video posts, 0 challenges); pass 3+ pending | `x_coverage.csv` + six metrics; windows: Posts→2026-02-10, Replies→2026-05-02, Media→2025-11-15 so far |
| B-05 | 12-item pilot — REDEFINED: manifest rows only, no media downloads | A4 | done | pilot manifest built (pilot_manifest.csv); categories marked untested |
| B-06 | Discovery metrics measurement (6 metrics) | A1 | done | metrics table (x_harvest_report.md, rumble_harvest_report.md) |
| B-10 | Download phase (LOWEST quality `wv*+wa/w`, per D-011) — starts only after links harvested + operator go | A4 | done (transcript run 2026-10-18) | media deleted after transcript stored; storage ledger |
| B-07 | Gate B report | lead | done (2026-10-18) | `ACCESS_GATE.md` + `GATE_B_APPROVED` |

## Milestone 1 remainder (post-Gate B)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| M1-01 | X discovery collector (listing-first) | A1 | done (passes 1–2) | `x_coverage.csv` + metrics |
| M1-02 | Rumble coverage | A2 | done | `rumble_coverage.csv` |
| M1-03 | Identity/dedup | A3 | pending | dedup decisions + ambiguity queue |
| M1-04 | Media pipeline, admission control (`src/archive/guards.py`), lowest quality `wv*+wa/w` (D-011) | A4 | done (transcript run) | verified assets + storage ledger |
| M1-05 | Transcription benchmarks + QA | A5 | pending | benchmark table + quality flags |
| M1-06 | Archive reports | A8 | pending | `INDEX.md`, `COVERAGE.md` |
| M1-07 | QA adversarial suite | A9 | pending | acceptance evidence per case |

## Milestone 2 (active)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| M2-01 | Entities | A6 | done | knowledge graph merged: 17,393 entities / 37,499 edges; `archive/exports/kg/` (entities.csv, relationships.csv, graph.html) |
| M2-02 | Claims/relations + Gate G timing | A7 | in progress | scenario pipeline: 51 clusters, 8 passes done; 43 clusters remaining (2, 3, 11-51) on the proxy models; `archive/exports/scenario_analysis.md` |
