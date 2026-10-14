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

## Phase B — access probes (after operator inputs)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| B-01 | Auth-handoff adapter, mechanism (a): Playwright context cookies → local-only jar for yt-dlp | lead | pending | adapter + 4 acceptance checks (playback, metadata, download, session refresh) |
| B-02 | Mechanism (b): cookies-from-browser persistent profile | lead | pending | test result |
| B-03 | Mechanism (c): Playwright in-context fetch | lead | pending | test result |
| B-04 | Probe: 1 public X video, 1 Rumble VOD, 1 other-site link — metadata-only | lead | done | `tests/probes/B-04_probes.md`: X OK (guest token, volatile), Rumble OK (no 403), YouTube OK via android client only |
| B-05 | 12-item pilot manifest; unavailable categories marked untested | A4 | pending | pilot manifest + verified assets + storage ledger |
| B-06 | Discovery metrics measurement (6 metrics) | A1 | pending | metrics table |
| B-07 | Gate B report | lead | pending | `ACCESS_GATE.md` — **STOP for operator go** |

## Milestone 1 remainder (post-Gate B)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| M1-01 | X discovery collector (listing-first) | A1 | pending | `x_coverage.csv` + metrics |
| M1-02 | Rumble coverage | A2 | pending | `rumble_coverage.csv` |
| M1-03 | Identity/dedup | A3 | pending | dedup decisions + ambiguity queue |
| M1-04 | Media pipeline, admission control, ≤720p | A4 | pending | verified assets + storage ledger |
| M1-05 | Transcription benchmarks + QA | A5 | pending | benchmark table + quality flags |
| M1-06 | Archive reports | A8 | pending | `INDEX.md`, `COVERAGE.md` |
| M1-07 | QA adversarial suite | A9 | pending | acceptance evidence per case |

## Milestone 2 (committed, blocked on M1)

| ID | Task | Owner | Status | Deliverable |
|---|---|---|---|---|
| M2-01 | Entities | A6 | pending | mention/entity exports + evidence links |
| M2-02 | Claims/relations + Gate G timing | A7 | pending | exports + measured timing |
