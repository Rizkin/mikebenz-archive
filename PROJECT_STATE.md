# PROJECT_STATE.md

Project: Mike Benz archive (X posts + linked video, subscriber content included).
Lead: coordinator agent per `prompts/coordinator.md` (v1.0).
Plan: execution plan as amended by `Mike_Benz_Archive_Execution_Plan_Analysis_v2.md` (amendments A–E accepted).

## Current phase

**M2 — transcript intelligence (active 2026-11-02).** Discovery, Gate B and the transcript run are done: 837 media items discovered, 255 transcripts produced, ~384k segments. The knowledge graph is merged (17,393 entities / 37,499 edges) and exported to CSV + a self-contained HTML viewer. The current workstream is the **scenario pipeline**: 51 topic clusters built from the transcripts, each given one model "pass" that extracts a YAML dossier (entities, rules, mechanics, decisions, stats, events). 8 clusters have a finished pass; the rest are queued.

Order: harvest → pilot manifest → Gate B (operator go = `GATE_B_APPROVED`) → transcripts → knowledge graph → scenario passes. See README "Pending / how to resume".

## Milestone structure (v2 amendment D)

| Milestone | Scope | Status |
|---|---|---|
| M1 — Reliable archive | Discovery, auth, downloads, captions/ASR, basic transcript QA, archive exports, recovery, backups, manual updates | Largely done: discovery, Gate B, transcript run complete. Remainder: A3 identity/dedup, A5 transcription benchmarks, A8 reports, A9 QA suite |
| M2 — Transcript intelligence | Entities, concepts, claims, relations, evidence checks, analysis reports | **Active.** Knowledge graph merged and exported; scenario passes in progress (8 of 51 clusters) |
| M3 — Optional enhancements | Automated diarization, later RAG | Optional; blocked on measurements |

## Gates

- **Gate B** — access/storage gate: **PASSED 2026-10-18** (`ACCESS_GATE.md`, operator go in `GATE_B_APPROVED`). Unblocked the transcript run.
- **Gate G** — analysis runtime gate: measured end-to-end seconds per transcript window; explicit projection of remaining corpus. **Effectively passed** by the measured transcript run (2026-10-18) and the KG/scenario passes; kept as a standing rule for any new bulk analysis.

## Non-negotiables (from coordinator prompt)

1. Never print/commit/transmit cookies, credentials, signed media URLs, or subscriber transcripts. Redacted fixtures only.
2. No bulk downloads until disk admission control works and Gate B passes. Enforced in code: `src/archive/guards.py` (`check_admission`, `require_gate_b`, `DOWNLOAD_FORMAT`).
3. Four counts reported separately: posts observed / media discovered / media archived / media transcribed. Never claim exhaustive history.
4. No access-control bypass (no CAPTCHA solving, proxies, rotating accounts, DRM circumvention). Challenges are operator boundaries.
5. Measured numbers only; experiments have hypothesis, metric, time budget, kill condition; two failed approaches → stop and report.

## Environment (see CAPABILITY_REPORT.md)

- Python 3.13 + uv; ffmpeg/ffprobe present; yt-dlp 2025.09.26 pinned in the venv.
- GPU: RTX 3050 Laptop, 4 GB, CC 8.6 — **differs from plan's GTX 1060 assumption** (see DECISIONS.md).
- Archive destination `D:/MikeBenz/archive` (confirmed by operator); working clone also lives on WSL at `~/code/mikebenz-archive`.

## Contract / schema version

- Manifest schema: v4 (see `db/migrations/`). v2/v3 added the knowledge graph; v4 added the scenario tables (`scenario_clusters`, `scenario_passes`).

## Operator inputs received (2026-10-14)

- [x] Archive destination: `D:/MikeBenz/archive` (skeleton created: media/, partials/, cache/, models/, exports/)
- [x] Free space at destination: 469 GB on D: (confirmed by operator)
- [x] Subscriber post URL (Phase B acceptance seed): `https://x.com/MikeBenzCyber/status/2110035646404554850`

## Phase B — history

- ~~Prompt acceptance tests (PAT-1..7)~~ — **all pass 2/2** (2026-10-14, see §4.4 iteration log).
- ~~Pinned env~~ — yt-dlp 2025.09.26, Playwright 1.55.0, Chromium 140.
- ~~B-04 metadata-only probes~~ — done: X public video reachable anonymously (guest token — treat as volatile); Rumble VOD fully cooperative; YouTube only via android player client (bot-challenge class on default clients). Captions discoverable metadata-only on all three.
- Auth-handoff adapter: built; mechanism (a) (Chrome over CDP + cookie jar) is the one used; its live acceptance checks still need a re-run (refresh check was fixed to probe with the refreshed jar).
- **Rumble seed confirmed by operator (2026-10-14):** the `MikeBenzCyber` Rumble channel is the intended seed page.
- Next operator action: sign into the dedicated browser profile and resolve all challenges (will be requested explicitly when the adapter is ready).

## Since Phase B — history

- **Discovery closed (2026-10-18):** X harvest passes 1–2 reached 1,785 posts; Rumble complete at 220 items. 837 media items discovered (220 Rumble, 617 X).
- **Gate B passed (2026-10-18):** `ACCESS_GATE.md` + `GATE_B_APPROVED`. Unblocked the download/transcript phase.
- **Transcript run (2026-10-18):** all videos ≥ 15 min transcribed — 255 active transcripts (~384k segments), ~417 h of audio. Media deleted after the transcript is stored; the archive keeps transcripts, not video.
- **Knowledge graph (2026-10-18):** 2,419 chunks extracted by model, merged into 17,393 entities / 37,499 edges. Exported to `archive/exports/kg/` (entities.csv, relationships.csv, graph.html).
- **Scenario pipeline (2026-11-01 →):** 51 topic clusters built from the transcripts; model passes extract a YAML dossier per cluster, then a conservative merge, a cross-cluster unification, a hand-curated rule set and an analysis report. 8 clusters have a finished pass; the rest are queued. See `archive/exports/scenario_analysis.md` for the current cross-check.
- **Provider strategy changed (2026-10-18):** extraction now runs on Kimi + GLM only (OpenAI removed); `scripts/kg_resume_loop.py` drives it unattended.
