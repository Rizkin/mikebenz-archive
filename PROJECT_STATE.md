# PROJECT_STATE.md

Project: Mike Benz archive (X posts + linked video, subscriber content included).
Lead: coordinator agent per `prompts/coordinator.md` (v1.0).
Plan: execution plan as amended by `Mike_Benz_Archive_Execution_Plan_Analysis_v2.md` (amendments A–E accepted).

## Current phase

**Phase B — discovery (parked 2026-10-15).** Link harvests done: Rumble complete (220 items), X pass 1 done (1,152 posts), X pass 2 pending. **Zero downloads.** Order: harvest → pilot manifest → Gate B (operator go = `GATE_B_APPROVED` marker file) → downloads. See README "Pending / how to resume".

## Milestone structure (v2 amendment D)

| Milestone | Scope | Status |
|---|---|---|
| M1 — Reliable archive | Discovery, auth, downloads, captions/ASR, basic transcript QA, archive exports, recovery, backups, manual updates | In progress (discovery; downloads blocked on Gate B) |
| M2 — Transcript intelligence | Entities, concepts, claims, relations, evidence checks, analysis reports | Committed; blocked on M1 |
| M3 — Optional enhancements | Automated diarization, later RAG | Optional; blocked on measurements |

## Gates

- **Gate B** — access/storage gate: STOP after Phase B pilot. Deliver `ACCESS_GATE.md` (versions, tested URLs, real storage estimate, throughput, blockers). No historical batch before operator go.
- **Gate G** — analysis runtime gate: measured end-to-end seconds per transcript window; explicit projection of remaining corpus. No full-analysis batch before this.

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

- Manifest schema: v1 (see `db/migrations/`).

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
